"""Shared helpers for @pytest.mark.docker_dev_live integration tests."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess

import psycopg
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPOSE_FILE = REPO_ROOT / "infra" / "docker-compose.yml"


def require_env(name: str, default: str | None = None) -> str:
    val = os.environ.get(name, default)
    if val is None or not str(val).strip():
        pytest.fail(f"Missing required live Docker env var: {name}")
    return str(val).strip()


def compose_cmd(*args: str, stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
    docker_exe = shutil.which("docker")
    assert docker_exe is not None, "docker executable not found in PATH"
    cmd = [docker_exe, "compose", "-f", str(COMPOSE_FILE), *args]
    return subprocess.run(
        cmd,
        input=stdin_text,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def pg_dsn(user: str, password: str) -> str:
    return psycopg.conninfo.make_conninfo(
        host=os.environ.get("PG_HOST", "127.0.0.1"),
        port=int(os.environ.get("PG_HOST_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "emlp_analytics"),
        user=user,
        password=password,
    )


def ro_dsn() -> str:
    return pg_dsn("emlp_ro_bi", require_env("EMLP_RO_BI_PASSWORD"))


def admin_dsn() -> str:
    return pg_dsn(os.environ.get("POSTGRES_USER", "postgres"), require_env("POSTGRES_PASSWORD"))


def superset_base_url() -> str:
    return os.environ.get("SUPERSET_BASE_URL", "http://127.0.0.1:8088").rstrip("/")
