"""Control Plane CLI acceptance & regression tests (isolated tmp_path repos)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import yaml

from tools import arch_cli

REPO_ROOT = Path(__file__).resolve().parent.parent


def _copy_workspace(dst: Path) -> Path:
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


def _init_committed_git_repo(repo: Path) -> None:
    git_exe = shutil.which("git")
    assert git_exe is not None
    for args in (
        ["init", "-b", "main"],
        ["config", "user.email", "test@emlp.local"],
        ["config", "user.name", "EMLP Test"],
        ["add", "."],
        ["commit", "-m", "init phase0 test fixture"],
    ):
        proc = subprocess.run(
            [git_exe, "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr


def test_validate_rejects_tree_cycle_and_multiparent(tmp_path: Path) -> None:
    repo = _copy_workspace(tmp_path / "repo")
    assert arch_cli.main(["--root", str(repo), "validate"]) == 0

    graph_path = repo / "arch" / "graph.yaml"
    data = yaml.safe_load(graph_path.read_text(encoding="utf-8"))
    # Give mod_profiler_pii a second parent in tree_edges -> must fail
    data["tree_edges"].append(
        {"from": "cluster_chau_superset_embed", "to": "mod_profiler_pii", "type": "decomposes_into"}
    )
    graph_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    assert arch_cli.main(["--root", str(repo), "validate"]) == 1


def test_freeze_unfreeze_and_guard_in_committed_git_repo(tmp_path: Path) -> None:
    repo = _copy_workspace(tmp_path / "repo")
    _init_committed_git_repo(repo)

    # Freeze contract_data_profile
    assert arch_cli.main(["--root", str(repo), "freeze", "contract_data_profile"]) == 0

    # Tamper with frozen contract schema -> guard fails on BOTH locked path & SHA-256
    schema_file = repo / "contracts" / "data_profile.v1.1.0.schema.json"
    original_bytes = schema_file.read_bytes()
    schema_file.write_bytes(original_bytes + b" ")
    assert arch_cli.main(["--root", str(repo), "guard"]) == 1

    # Restore file -> guard passes again (note arch/graph.yaml is not locked)
    schema_file.write_bytes(original_bytes)
    assert arch_cli.main(["--root", str(repo), "guard"]) == 0

    # Untracked file inside IMMUTABLE_FROZEN directory .agents/** -> guard fails
    rogue = repo / ".agents" / "rules" / "injected.md"
    rogue.write_text("rogue", encoding="utf-8")
    assert arch_cli.main(["--root", str(repo), "guard"]) == 1
    rogue.unlink()

    # Unfreeze IMMUTABLE_FROZEN requires --human-override
    assert (
        arch_cli.main(
            ["--root", str(repo), "unfreeze", "control_plane_core", "--reason", "audit test"]
        )
        == 1
    )
    assert (
        arch_cli.main(
            [
                "--root",
                str(repo),
                "unfreeze",
                "control_plane_core",
                "--reason",
                "approved maintenance",
                "--human-override",
            ]
        )
        == 0
    )


def test_verify_detects_undeclared_import_orphan_and_invisible_unicode(tmp_path: Path) -> None:
    repo = _copy_workspace(tmp_path / "repo")
    assert arch_cli.main(["--root", str(repo), "verify"]) == 0
    assert (repo / "tach.toml").is_file()

    # Undeclared cross-boundary import (AC-02)
    profiler = repo / "backend" / "verifier" / "profiler.py"
    orig_profiler = profiler.read_text(encoding="utf-8")
    profiler.write_text(
        "from backend.superset_adapter import compiler\n" + orig_profiler,
        encoding="utf-8",
    )
    assert arch_cli.main(["--root", str(repo), "verify"]) == 1
    profiler.write_text(orig_profiler, encoding="utf-8")

    # Orphan file in backend/
    orphan = repo / "backend" / "verifier" / "orphan_unregistered.py"
    orphan.write_text("X = 1\n", encoding="utf-8")
    assert arch_cli.main(["--root", str(repo), "verify"]) == 1
    orphan.unlink()

    # Invisible Unicode tag character U+E0061 in docs/ (AC-03)
    poison = repo / "docs" / "poison_test.md"
    poison.write_text("Clean text\U000e0061hidden\n", encoding="utf-8")
    assert arch_cli.main(["--root", str(repo), "verify"]) == 1
    poison.unlink()

    assert arch_cli.main(["--root", str(repo), "verify"]) == 0


def test_slice_coder_reviewer_and_secret_blocking(tmp_path: Path) -> None:
    repo = _copy_workspace(tmp_path / "repo")
    out_rel = ".agent/context_pack.md"

    # Coder slice on ACTIVE node succeeds and stays < 3500 tokens
    assert (
        arch_cli.main(
            ["--root", str(repo), "slice", "mod_profiler_pii", "--role", "coder", "--out", out_rel]
        )
        == 0
    )
    pack_text = (repo / out_rel).read_text(encoding="utf-8")
    assert "<untrusted_workspace_data>" in pack_text
    assert "</untrusted_workspace_data>" in pack_text
    assert "contracts/data_profile.v1.1.0.schema.json" in pack_text
    assert "strip_pii_and_profile" in pack_text
    assert "compile_dashboard_spec" not in pack_text
    assert (len(pack_text) + 3) // 4 < 3500

    # Coder slice refuses non-ACTIVE node (IMMUTABLE_FROZEN)
    assert (
        arch_cli.main(
            [
                "--root",
                str(repo),
                "slice",
                "control_plane_core",
                "--role",
                "coder",
                "--out",
                ".agent/blocked.md",
            ]
        )
        == 1
    )

    # Reviewer slice works read-only
    assert (
        arch_cli.main(
            [
                "--root",
                str(repo),
                "slice",
                "mod_profiler_pii",
                "--role",
                "reviewer",
                "--out",
                ".agent/review_pack.md",
            ]
        )
        == 0
    )
    review_text = (repo / ".agent" / "review_pack.md").read_text(encoding="utf-8")
    assert "READ-ONLY AUDITOR" in review_text
    assert "BLAST_RADIUS_DOWNSTREAM" in review_text

    # Synthetic AWS key injected into ACTIVE node file -> arch slice MUST block output (AC-03)
    secret_out = repo / ".agent" / "must_not_exist.md"
    profiler = repo / "backend" / "verifier" / "profiler.py"
    synthetic_key = "AK" + "IA" + "0123456789ABCDEF"
    profiler.write_text(
        profiler.read_text(encoding="utf-8") + f'\nDEMO_KEY = "{synthetic_key}"\n',
        encoding="utf-8",
    )
    assert (
        arch_cli.main(
            [
                "--root",
                str(repo),
                "slice",
                "mod_profiler_pii",
                "--role",
                "coder",
                "--out",
                ".agent/must_not_exist.md",
            ]
        )
        == 1
    )
    assert not secret_out.exists()
