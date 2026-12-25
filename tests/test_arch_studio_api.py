"""Phase 1 Verification Suite: AC-04 (Local API Security) and AC-06 (Dual-View SSOT Sync)."""

from __future__ import annotations

import copy
import os
import secrets
import shutil
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from tools import arch_cli, arch_studio_api

REPO_ROOT = Path(__file__).resolve().parent.parent


def _copy_studio_fixture(dst: Path) -> Path:
    for rel in (
        "arch",
        "contracts",
        "db",
        "infra",
        "scripts",
        "backend",
        "frontend",
        "tests",
        "docs",
        ".agents",
        ".github",
        "tools",
        "AGENTS.md",
        ".pre-commit-config.yaml",
        "pyproject.toml",
    ):
        src = REPO_ROOT / rel
        target = dst / rel
        if src.is_dir():
            shutil.copytree(
                src,
                target,
                ignore=shutil.ignore_patterns(
                    "__pycache__", "*.pyc", ".pytest_cache", "node_modules", "dist"
                ),
            )
        elif src.is_file():
            shutil.copy2(src, target)
    return dst


def _make_client(repo: Path) -> tuple[TestClient, str]:
    token = secrets.token_urlsafe(32)
    app = arch_studio_api.create_app(repo_root=repo, port=8765, session_token=token)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    return client, token


def test_ac04_missing_or_wrong_bearer_token_returns_401(tmp_path: Path) -> None:
    """AC-04.1: Request to /api/graph without valid Bearer token MUST return HTTP 401."""
    repo = _copy_studio_fixture(tmp_path / "repo")
    client, _token = _make_client(repo)

    resp_missing = client.get("/api/graph")
    assert resp_missing.status_code == 401

    resp_wrong = client.get(
        "/api/graph",
        headers={"Authorization": "Bearer wrong-token-value"},
    )
    assert resp_wrong.status_code == 401

    resp_slice_unauth = client.post("/api/slice/mod_profiler_pii?role=coder")
    assert resp_slice_unauth.status_code == 401


def test_ac04_dns_rebinding_host_and_csrf_origin_return_403(tmp_path: Path) -> None:
    """AC-04.2: Spoofed Host: evil.com or disallowed Origin MUST return HTTP 403."""
    repo = _copy_studio_fixture(tmp_path / "repo")
    client, token = _make_client(repo)
    auth = {"Authorization": f"Bearer {token}"}

    resp_evil_host = client.get(
        "/api/graph",
        headers={**auth, "Host": "evil.com"},
    )
    assert resp_evil_host.status_code == 403

    resp_evil_origin = client.get(
        "/api/graph",
        headers={**auth, "Origin": "https://evil.example.com"},
    )
    assert resp_evil_origin.status_code == 403

    # Allowed local Vite origin passes with CORS header
    resp_vite_origin = client.get(
        "/api/graph",
        headers={**auth, "Origin": "http://127.0.0.1:5173"},
    )
    assert resp_vite_origin.status_code == 200
    assert resp_vite_origin.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"

    # OPTIONS preflight from allowed Vite origin succeeds; evil origin gets 403
    preflight_ok = client.options(
        "/api/graph",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "PUT",
        },
    )
    assert preflight_ok.status_code == 204
    assert preflight_ok.headers.get("access-control-allow-origin") == "http://localhost:5173"

    preflight_bad = client.options(
        "/api/graph",
        headers={
            "Origin": "http://evil.com:5173",
            "Access-Control-Request-Method": "PUT",
        },
    )
    assert preflight_bad.status_code == 403


def test_ac04_path_traversal_returns_403(tmp_path: Path) -> None:
    """AC-04.3: /api/example?path=../../.env and traversal payloads MUST return HTTP 403."""
    repo = _copy_studio_fixture(tmp_path / "repo")
    client, token = _make_client(repo)
    auth = {"Authorization": f"Bearer {token}"}

    for bad_path in (
        "../../.env",
        "..\\..\\.env",
        "../data_profile.schema.json",
        "/etc/passwd",
        "C:/Windows/System32/drivers/etc/hosts",
        "secret_dump.json",
    ):
        resp = client.get("/api/example", params={"path": bad_path}, headers=auth)
        assert resp.status_code == 403, f"Expected 403 for {bad_path!r}, got {resp.status_code}"

    ok_resp = client.get(
        "/api/example",
        params={"path": "contracts/examples/data_profile.v1.1.0.example.json"},
        headers=auth,
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["filename"] == "data_profile.v1.1.0.example.json"
    assert body["content"]["dataset_id"] == "v_biz_orders_daily_no_pii"


def test_ac04_symlink_escape_returns_403(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-04.3b: Escaping symlink inside contracts/examples/ MUST return HTTP 403."""
    repo = _copy_studio_fixture(tmp_path / "repo")
    client, token = _make_client(repo)
    auth = {"Authorization": f"Bearer {token}"}

    outside_file = tmp_path / "outside.json"
    outside_file.write_text('{"leaked": true}\n', encoding="utf-8")
    symlink_path = repo / "contracts" / "examples" / "escape_link.json"

    try:
        os.symlink(outside_file, symlink_path)
    except OSError:
        # Windows without Developer Mode denies unprivileged os.symlink; simulate escaping symlink cleanly
        symlink_path.write_text('{"placeholder": true}\n', encoding="utf-8")
        orig_is_symlink = Path.is_symlink
        orig_resolve = Path.resolve

        def fake_is_symlink(self: Path) -> bool:
            if self.name == "escape_link.json":
                return True
            return orig_is_symlink(self)

        def fake_resolve(self: Path, strict: bool = False) -> Path:
            if self.name == "escape_link.json":
                return orig_resolve(outside_file, strict=strict)
            return orig_resolve(self, strict=strict)

        monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
        monkeypatch.setattr(Path, "resolve", fake_resolve)

    resp_symlink = client.get(
        "/api/example",
        params={"path": "escape_link.json"},
        headers=auth,
    )
    assert resp_symlink.status_code == 403


def test_ac04_refuses_binding_non_loopback_host(tmp_path: Path) -> None:
    """Server refuses binding 0.0.0.0 or any non-127.0.0.1 host."""
    with pytest.raises(ValueError, match="127.0.0.1"):
        arch_studio_api.run_server(host="0.0.0.0", port=8765, repo_root=tmp_path)


def test_ac06_put_graph_adds_child_node_and_passes_arch_validate(tmp_path: Path) -> None:
    """AC-06: PUT /api/graph adds new child node cleanly, persists arch/graph.yaml, passes arch validate."""
    repo = _copy_studio_fixture(tmp_path / "repo")
    client, token = _make_client(repo)
    auth = {"Authorization": f"Bearer {token}"}

    graph_resp = client.get("/api/graph", headers=auth)
    assert graph_resp.status_code == 200
    graph = graph_resp.json()
    orig_count = len(graph["nodes"])

    # 1. Attempting to tamper with IMMUTABLE_FROZEN node MUST fail with 403
    tampered = copy.deepcopy(graph)
    for node in tampered["nodes"]:
        if node["id"] == "control_plane_core":
            node["state"] = "ACTIVE"
    resp_immutable = client.put("/api/graph", json=tampered, headers=auth)
    assert resp_immutable.status_code == 403

    # 2. Broken tree (missing decomposes_into parent) MUST fail with 422 without modifying disk
    broken_tree = copy.deepcopy(graph)
    broken_tree["nodes"].append(
        {
            "id": "fb_orphan_node",
            "type": "feedback_item",
            "title": "Orphan Feedback",
            "summary": "Missing tree edge",
            "owner": "shared",
            "state": "DRAFT",
            "trust_zone": "DEV_CONTROL_PLANE",
            "data_classification": "PUBLIC",
            "code_paths": [],
            "security_invariants": ["Must attach to parent."],
        }
    )
    resp_broken = client.put("/api/graph", json=broken_tree, headers=auth)
    assert resp_broken.status_code == 422

    # 3. Valid child node with decomposes_into edge MUST succeed and pass arch validate
    updated = copy.deepcopy(graph)
    updated["nodes"].append(
        {
            "id": "fb_mentor_w2_test",
            "type": "feedback_item",
            "title": "Mentor Week 2 Note",
            "summary": "Verify dual-view Mindmap and Blast-Radius synchronization.",
            "owner": "shared",
            "state": "DRAFT",
            "trust_zone": "DEV_CONTROL_PLANE",
            "data_classification": "PUBLIC",
            "code_paths": [],
            "security_invariants": ["Mentor notes never contain PII."],
            "checklist": [
                {
                    "id": "W2-01",
                    "item": "Check Mindmap Mentor Mode contract drawer.",
                    "status": "OPEN",
                }
            ],
        }
    )
    updated["tree_edges"].append(
        {
            "from": "cluster_governance_control",
            "to": "fb_mentor_w2_test",
            "type": "decomposes_into",
        }
    )

    put_resp = client.put("/api/graph", json=updated, headers=auth)
    assert put_resp.status_code == 200
    assert len(put_resp.json()["nodes"]) == orig_count + 1

    # Confirm persisted arch/graph.yaml passes arch validate
    assert arch_cli.main(["--root", str(repo), "validate"]) == 0

    # Confirm POST /api/slice returns bounded coder context pack
    slice_resp = client.post(
        "/api/slice/mod_profiler_pii",
        params={"role": "coder"},
        headers=auth,
    )
    assert slice_resp.status_code == 200
    sliced = slice_resp.json()
    assert sliced["node_id"] == "mod_profiler_pii"
    assert sliced["est_tokens"] < 3500
    assert "gate_zero_pii" in sliced["content"]
    assert "<untrusted_workspace_data>" in sliced["content"]
