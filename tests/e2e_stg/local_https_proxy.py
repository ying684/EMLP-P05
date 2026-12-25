"""Local ephemeral HTTPS TLS servers for FastAPI+Vite bundle and Superset 6.1.0 reverse proxy."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import ipaddress
from pathlib import Path
import secrets
import shutil
import socket
import tempfile
import threading
import time
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import BaseModel
from starlette.applications import Starlette
from starlette.requests import Request as StarletteRequest
from starlette.responses import Response as StarletteResponse
from starlette.routing import Route
import uvicorn

_HOP_BY_HOP = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "content-encoding",
        "content-length",
    }
)


def find_free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def generate_ephemeral_localhost_tls() -> tuple[Path, Path, Path]:
    """Generate ephemeral self-signed TLS cert+key in OS temp dir for localhost/127.0.0.1."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="emlp_local_tls_"))
    priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(priv_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=2))
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName("localhost"),
                    x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
                ]
            ),
            critical=False,
        )
        .sign(priv_key, hashes.SHA256())
    )
    cert_path = tmp_dir / "localhost_cert.crt"
    key_path = tmp_dir / "localhost_priv.dat"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        priv_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    return tmp_dir, cert_path, key_path


def build_superset_reverse_proxy_app(upstream_http_url: str, public_host: str) -> Starlette:
    """Create Starlette async reverse proxy terminating HTTPS and forwarding to Superset HTTP."""
    upstream = upstream_http_url.rstrip("/")

    async def _proxy(request: StarletteRequest) -> StarletteResponse:
        path = request.url.path
        query = request.url.query
        target_url = f"{upstream}{path}" + (f"?{query}" if query else "")
        req_headers: dict[str, str] = {}
        for k, v in request.headers.items():
            low = k.lower()
            if low in _HOP_BY_HOP or low in {"host", "accept-encoding"}:
                continue
            req_headers[k] = v
        req_headers["Host"] = public_host
        req_headers["X-Forwarded-Proto"] = "https"
        req_headers["X-Forwarded-Host"] = public_host
        req_headers["X-Forwarded-For"] = "127.0.0.1"
        body = await request.body()

        async with httpx.AsyncClient(follow_redirects=False, timeout=60.0) as client:
            upstream_resp = await client.request(
                method=request.method,
                url=target_url,
                headers=req_headers,
                content=body,
            )

        out = StarletteResponse(
            content=upstream_resp.content,
            status_code=upstream_resp.status_code,
        )
        for k, v in upstream_resp.headers.multi_items():
            low = k.lower()
            if low in _HOP_BY_HOP:
                continue
            if low == "location":
                v = v.replace(f"http://{public_host}", f"https://{public_host}")
                v = v.replace(upstream, f"https://{public_host}")
            out.headers.append(k, v)
        return out

    return Starlette(
        routes=[
            Route("/{path:path}", _proxy, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]),
            Route("/", _proxy, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]),
        ]
    )


class _TestLoginPayload(BaseModel):
    tenant_id: str
    user_id: str


def attach_test_session_and_frontend(
    app: FastAPI,
    *,
    sessions: dict[str, tuple[str, str]],
    frontend_dist_dir: Path,
) -> FastAPI:
    """Attach server-side cookie login route and built Vite bundle to FastAPI E2E app."""

    @app.post("/api/v1/test-auth/login")
    def test_auth_login(payload: _TestLoginPayload) -> JSONResponse:
        sid = secrets.token_urlsafe(24)
        sessions[sid] = (payload.tenant_id, payload.user_id)
        resp = JSONResponse(status_code=200, content={"status": "ok", "authenticated": True})
        resp.set_cookie(
            key="emlp_session_id",
            value=sid,
            httponly=True,
            secure=True,
            samesite="lax",
            path="/",
        )
        return resp

    if not frontend_dist_dir.is_dir() or not (frontend_dist_dir / "index.html").is_file():
        raise FileNotFoundError(
            f"Built Vite bundle missing at {frontend_dist_dir}; run 'npm --prefix frontend run build' first."
        )
    app.mount("/", StaticFiles(directory=str(frontend_dist_dir), html=True), name="wizard_frontend")
    return app


def make_cookie_session_resolver(sessions: dict[str, tuple[str, str]]) -> Any:
    def _resolve(request: Request) -> tuple[str, str]:
        sid = request.cookies.get("emlp_session_id", "")
        if sid not in sessions:
            raise PermissionError("Missing or expired server-side test session cookie")
        return sessions[sid]

    return _resolve


class BackgroundHttpsServer:
    """Manage a background uvicorn HTTPS server on 127.0.0.1 with clean shutdown."""

    def __init__(self, asgi_app: Any, *, port: int, cert_path: Path, key_path: Path) -> None:
        config = uvicorn.Config(
            app=asgi_app,
            host="127.0.0.1",
            port=port,
            ssl_certfile=str(cert_path),
            ssl_keyfile=str(key_path),
            log_level="warning",
            access_log=False,
        )
        self._server = uvicorn.Server(config)
        self._server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self.port = port

    def start(self, timeout: float = 15.0) -> None:
        self._thread.start()
        deadline = time.monotonic() + timeout
        while not self._server.started and time.monotonic() < deadline:
            if not self._thread.is_alive():
                raise RuntimeError(f"Background HTTPS server on port {self.port} exited prematurely")
            time.sleep(0.05)
        if not self._server.started:
            raise TimeoutError(f"Background HTTPS server on port {self.port} did not start within {timeout}s")

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10.0)


def cleanup_tls_dir(tmp_dir: Path | None) -> None:
    if tmp_dir is not None and tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)
