#!/usr/bin/env python3
"""EMLP-P05 Phase 1 Hardened Local Studio API (FastAPI + Uvicorn).

Security Controls:
  - Strictly binds 127.0.0.1 only (binding 0.0.0.0 or non-loopback raises ValueError).
  - Anti-DNS Rebinding & CSRF middleware validating Host and Origin headers (HTTP 403).
  - Per-session 256-bit random Bearer token required on every /api/* endpoint (HTTP 401).
  - Strict Path Traversal & symlink escape containment on arch/graph.yaml and contracts/examples/ (HTTP 403).
  - PUT /api/graph validates via tools.arch_cli.cmd_validate and rejects edits to IMMUTABLE_FROZEN nodes.
"""

from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import tempfile
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, Response
import uvicorn
import yaml

from tools import arch_cli

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEFAULT_ALLOWED_ORIGINS = frozenset(
    {
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    }
)
NODE_ID_PATTERN = re.compile(r"^[a-z0-9_]+$")
IMMUTABLE_PROTECTED_FIELDS = (
    "id",
    "type",
    "state",
    "owner",
    "trust_zone",
    "data_classification",
    "code_paths",
    "security_invariants",
)


def _check_contained_no_symlink_escape(allowed_root: Path, candidate_rel: str) -> Path:
    """Resolve candidate_rel inside allowed_root; raise HTTP 403 on traversal or escaping symlink."""
    if not candidate_rel or "\x00" in candidate_rel:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or empty path",
        )

    normalized = candidate_rel.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[a-zA-Z]:", normalized):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Absolute paths are forbidden",
        )

    raw_parts = [p for p in normalized.split("/") if p not in ("", ".")]
    if not raw_parts or any(part == ".." for part in raw_parts):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Path traversal sequence '..' is forbidden",
        )

    root_resolved = allowed_root.resolve()
    current = root_resolved
    for part in raw_parts:
        current = current / part
        if current.is_symlink():
            link_target = current.resolve()
            if not link_target.is_relative_to(root_resolved):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Symlink escaping allowed root is forbidden",
                )

    resolved_target = current.resolve()
    if not resolved_target.is_relative_to(root_resolved):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Resolved path escapes allowed directory",
        )
    return resolved_target


def _resolve_graph_file(repo_root: Path) -> Path:
    arch_dir = (repo_root / "arch").resolve()
    target = _check_contained_no_symlink_escape(arch_dir, "graph.yaml")
    if not target.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="arch/graph.yaml not found",
        )
    return target


def _resolve_example_file(repo_root: Path, raw_path: str) -> Path:
    cleaned = raw_path.strip().replace("\\", "/")
    if cleaned.startswith("contracts/examples/"):
        cleaned = cleaned[len("contracts/examples/") :]
    if arch_cli.is_forbidden_secret_path(cleaned):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access to forbidden secret/credential path denied",
        )
    examples_root = (repo_root / "contracts" / "examples").resolve()
    resolved = _check_contained_no_symlink_escape(examples_root, cleaned)
    if resolved.suffix.lower() != ".json":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only .json example files under contracts/examples/ are accessible",
        )
    if not resolved.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Example file not found: {cleaned}",
        )
    return resolved


def _assert_immutable_nodes_unchanged(
    existing_graph: dict[str, Any], candidate_graph: dict[str, Any]
) -> None:
    existing_nodes = {
        node["id"]: node
        for node in existing_graph.get("nodes", [])
        if isinstance(node, dict) and "id" in node
    }
    candidate_nodes = {
        node["id"]: node
        for node in candidate_graph.get("nodes", [])
        if isinstance(node, dict) and "id" in node
    }

    for nid, orig in existing_nodes.items():
        if orig.get("state") == "IMMUTABLE_FROZEN":
            updated = candidate_nodes.get(nid)
            if updated is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Cannot delete IMMUTABLE_FROZEN node '{nid}'",
                )
            if updated.get("state") != "IMMUTABLE_FROZEN":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Cannot change state of IMMUTABLE_FROZEN node '{nid}' via Studio API",
                )
            for field in IMMUTABLE_PROTECTED_FIELDS:
                if updated.get(field) != orig.get(field):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Cannot modify protected field '{field}' on IMMUTABLE_FROZEN node '{nid}'",
                    )


def _validate_candidate_graph(repo_root: Path, candidate_graph: dict[str, Any]) -> str:
    """Validate candidate graph via arch_cli.cmd_validate in an isolated staging dir."""
    serialized = yaml.safe_dump(
        candidate_graph,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=120,
    )

    # Scan candidate YAML for invisible Unicode (Rules File Backdoor / Trojan Source)
    for idx, ch in enumerate(serialized):
        if arch_cli.is_invisible_unicode(ord(ch), idx):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Rejected invisible Unicode character U+{ord(ch):04X} in graph payload",
            )

    with tempfile.TemporaryDirectory(prefix="emlp_validate_") as tmp_dir_str:
        tmp_root = Path(tmp_dir_str)
        tmp_arch = tmp_root / "arch"
        tmp_arch.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo_root / "arch" / "graph.schema.json", tmp_arch / "graph.schema.json")
        (tmp_arch / "graph.yaml").write_text(serialized, encoding="utf-8", newline="\n")

        contracts_src = repo_root / "contracts"
        if contracts_src.is_dir():
            shutil.copytree(contracts_src, tmp_root / "contracts")

        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
            rc = arch_cli.cmd_validate(tmp_root)

        if rc != 0:
            err_msg = (stderr_buf.getvalue() or stdout_buf.getvalue()).strip()
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=err_msg or "Graph failed arch validate",
            )

    return serialized


def _atomic_write_graph(graph_path: Path, rendered_yaml: str) -> None:
    tmp_file = graph_path.parent / f".graph.yaml.{secrets.token_hex(6)}.tmp"
    try:
        tmp_file.write_text(rendered_yaml, encoding="utf-8", newline="\n")
        os.replace(tmp_file, graph_path)
    finally:
        if tmp_file.exists():
            tmp_file.unlink(missing_ok=True)


def create_app(
    *,
    repo_root: Path | None = None,
    port: int = DEFAULT_PORT,
    session_token: str | None = None,
    allowed_origins: frozenset[str] = DEFAULT_ALLOWED_ORIGINS,
) -> FastAPI:
    """Create hardened FastAPI Studio application bound to a local repo_root."""
    resolved_root = (repo_root or arch_cli.default_repo_root()).resolve()
    active_token = session_token if session_token is not None else secrets.token_urlsafe(32)
    allowed_hosts = frozenset({f"127.0.0.1:{port}", f"localhost:{port}"})

    app = FastAPI(
        title="EMLP-P05 Architecture Studio API (Local Hardened)",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.repo_root = resolved_root
    app.state.session_token = active_token
    app.state.allowed_hosts = allowed_hosts
    app.state.allowed_origins = allowed_origins

    def _apply_security_headers(response: Response, origin: str | None) -> Response:
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        if origin and origin in allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
        return response

    @app.middleware("http")
    async def host_and_origin_guard(request: Request, call_next: Any) -> Response:
        host_header = (request.headers.get("host") or "").strip().lower()
        if host_header not in allowed_hosts:
            return _apply_security_headers(
                JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"detail": "Forbidden Host header (DNS Rebinding protection)"},
                ),
                None,
            )

        origin_header = request.headers.get("origin")
        clean_origin = origin_header.strip() if origin_header is not None else None
        if clean_origin is not None and clean_origin not in allowed_origins:
            return _apply_security_headers(
                JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"detail": "Forbidden Origin header (CSRF protection)"},
                ),
                None,
            )

        if request.method == "OPTIONS":
            preflight = Response(status_code=status.HTTP_204_NO_CONTENT)
            if clean_origin in allowed_origins:
                preflight.headers["Access-Control-Allow-Methods"] = "GET, PUT, POST, OPTIONS"
                preflight.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
                preflight.headers["Access-Control-Max-Age"] = "600"
            return _apply_security_headers(preflight, clean_origin)

        response = await call_next(request)
        return _apply_security_headers(response, clean_origin)

    def require_bearer_token(request: Request) -> None:
        auth_header = request.headers.get("authorization") or ""
        prefix = "Bearer "
        if not auth_header.startswith(prefix):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing Bearer token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        provided = auth_header[len(prefix) :].strip()
        if not provided or not secrets.compare_digest(provided, app.state.session_token):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Bearer token",
                headers={"WWW-Authenticate": "Bearer"},
            )

    @app.get("/api/graph", dependencies=[Depends(require_bearer_token)])
    def get_graph() -> dict[str, Any]:
        graph_file = _resolve_graph_file(app.state.repo_root)
        data = yaml.safe_load(graph_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="arch/graph.yaml is not a valid YAML object",
            )
        return data

    @app.put("/api/graph", dependencies=[Depends(require_bearer_token)])
    def put_graph(payload: dict[str, Any]) -> dict[str, Any]:
        graph_file = _resolve_graph_file(app.state.repo_root)
        existing = yaml.safe_load(graph_file.read_text(encoding="utf-8"))
        if not isinstance(existing, dict):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Existing arch/graph.yaml is invalid",
            )

        _assert_immutable_nodes_unchanged(existing, payload)
        rendered_yaml = _validate_candidate_graph(app.state.repo_root, payload)
        _atomic_write_graph(graph_file, rendered_yaml)
        return payload

    @app.get("/api/example", dependencies=[Depends(require_bearer_token)])
    def get_example(path: str = Query(..., min_length=1)) -> dict[str, Any]:
        target = _resolve_example_file(app.state.repo_root, path)
        try:
            content = json.loads(target.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Invalid JSON in example file: {exc}",
            ) from exc
        rel_posix = target.relative_to(app.state.repo_root).as_posix()
        return {
            "path": rel_posix,
            "filename": target.name,
            "content": content,
        }

    @app.post("/api/slice/{node_id}", dependencies=[Depends(require_bearer_token)])
    def post_slice(
        node_id: str,
        role: Literal["coder", "reviewer"] = Query("coder"),
    ) -> dict[str, Any]:
        if not NODE_ID_PATTERN.match(node_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid node_id format",
            )

        out_rel = f".agent/studio_slice_{node_id}_{role}.md"
        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
            rc = arch_cli.cmd_slice(app.state.repo_root, node_id, role, out_rel)

        if rc != 0:
            err_msg = (stderr_buf.getvalue() or stdout_buf.getvalue()).strip()
            code = (
                status.HTTP_404_NOT_FOUND
                if "Unknown node_id" in err_msg
                else status.HTTP_422_UNPROCESSABLE_CONTENT
            )
            raise HTTPException(status_code=code, detail=err_msg or "arch slice failed")

        out_file = _check_contained_no_symlink_escape(
            (app.state.repo_root / ".agent").resolve(),
            f"studio_slice_{node_id}_{role}.md",
        )
        content = out_file.read_text(encoding="utf-8")
        est_tokens = max(1, (len(content) + 3) // 4)
        return {
            "node_id": node_id,
            "role": role,
            "chars": len(content),
            "est_tokens": est_tokens,
            "content": content,
        }

    return app


def run_server(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    repo_root: Path | None = None,
) -> None:
    if host != "127.0.0.1":
        raise ValueError(
            f"Refusing to bind '{host}'. Studio API MUST bind strictly to 127.0.0.1 (0.0.0.0 is forbidden)."
        )
    if not (1024 <= port <= 65535):
        raise ValueError(f"Port must be between 1024 and 65535, got {port}")

    token = secrets.token_urlsafe(32)
    app = create_app(repo_root=repo_root, port=port, session_token=token)
    launch_url = f"http://127.0.0.1:5173/#token={token}&api=http://127.0.0.1:{port}"
    print("=" * 72)
    print("EMLP-P05 Architecture Studio API (Hardened Loopback Mode)")
    print(f"API Endpoint  : http://127.0.0.1:{port}")
    print(f"Studio UI URL : {launch_url}")
    print("Note: Token is held strictly in memory for this session only.")
    print("=" * 72)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="arch-studio",
        description="Run hardened EMLP-P05 Architecture Studio local API (127.0.0.1 only).",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help="Bind host (only 127.0.0.1 is permitted).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help="Local TCP port (default: 8765).",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Override repository root directory.",
    )
    args = parser.parse_args(argv)
    run_server(host=args.host, port=args.port, repo_root=args.root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
