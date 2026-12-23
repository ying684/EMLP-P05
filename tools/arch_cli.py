#!/usr/bin/env python3
"""EMLP-P05 Control Plane CLI Orchestrator (Phase 0).

Subcommands:
  - validate : Validate arch/graph.yaml against arch/graph.schema.json and tree invariants.
  - freeze   : Lock a node/contract (requires verifies test_case for non-contracts; hashes schema_file).
  - unfreeze : Unlock a node with mandatory --reason (--human-override required for IMMUTABLE_FROZEN).
  - slice    : Build deterministic, 3-zone, secret-scanned context pack for coder or reviewer roles.
  - guard    : Block edits to FROZEN/IMMUTABLE_FROZEN paths and verify frozen contract SHA-256 hashes.
  - verify   : Check declared/orphan paths, generate tach.toml + AST boundary check, scan invisible Unicode.
"""

from __future__ import annotations

import argparse
import ast
from collections import defaultdict, deque
from datetime import datetime, timezone
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

import jsonschema
from jsonschema import Draft202012Validator
import yaml

LOCKED_STATES = frozenset({"FROZEN", "IMMUTABLE_FROZEN"})
DEPENDENCY_EDGE_TYPES = frozenset(
    {"produces", "consumes", "depends_on", "verifies", "enforces", "blocks"}
)
UNICODE_SCAN_ROOTS = ("AGENTS.md", ".agents", "arch", "docs", "contracts")
ORPHAN_SCAN_ROOTS = ("backend", "frontend")

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AWS_ACCESS_KEY_ID", re.compile(r"\b(?:AKIA|ASIA|AIDA|AROA)[0-9A-Z]{16}\b")),
    (
        "AWS_SECRET_ACCESS_KEY",
        re.compile(
            r"(?i)\baws[_-]?secret[_-]?(?:access[_-]?)?key\b\s*[:=]\s*['\"]?[A-Za-z0-9/+=]{40}['\"]?"
        ),
    ),
    (
        "GITHUB_TOKEN",
        re.compile(r"\b(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,})\b"),
    ),
    (
        "API_KEY_PREFIX",
        re.compile(r"\b(?:sk-[A-Za-z0-9_-]{20,}|xox[baprs]-[A-Za-z0-9-]{10,})\b"),
    ),
    (
        "PEM_PRIVATE_KEY",
        re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"),
    ),
    (
        "DATABASE_URI_CREDENTIALS",
        re.compile(
            r"(?i)\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^:\s/@]+:[^@\s/]+@"
        ),
    ),
    (
        "HARDCODED_SECRET_ASSIGNMENT",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|private[_-]?key|db[_-]?password|superset[_-]?password)\b\s*[:=]\s*['\"][A-Za-z0-9/+_=.-]{16,}['\"]"
        ),
    ),
)


def default_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def to_posix_rel(path: Path, repo_root: Path) -> str:
    return path.resolve().relative_to(repo_root.resolve()).as_posix()


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    norm = pattern.replace("\\", "/").strip("/")
    i = 0
    n = len(norm)
    parts: list[str] = ["^"]
    while i < n:
        if norm.startswith("**/", i):
            parts.append("(?:.*/)?")
            i += 3
        elif norm.startswith("/**", i) and i + 3 == n:
            parts.append("/.*")
            i += 3
        elif norm.startswith("**", i):
            parts.append(".*")
            i += 2
        elif norm[i] == "*":
            parts.append("[^/]*")
            i += 1
        elif norm[i] == "?":
            parts.append("[^/]")
            i += 1
        else:
            parts.append(re.escape(norm[i]))
            i += 1
    parts.append("$")
    return re.compile("".join(parts))


def match_glob(rel_posix_path: str, pattern: str) -> bool:
    clean_path = rel_posix_path.replace("\\", "/")
    while clean_path.startswith("./"):
        clean_path = clean_path[2:]
    return glob_to_regex(pattern).match(clean_path) is not None


def is_glob_pattern(pattern: str) -> bool:
    return any(ch in pattern for ch in ("*", "?", "["))


def is_forbidden_secret_path(rel_posix_path: str) -> bool:
    clean = rel_posix_path.replace("\\", "/").strip("/")
    for part in clean.split("/"):
        low = part.lower()
        if low == ".env" or low.startswith(".env."):
            return True
        if low.endswith(".pem") or low.endswith(".key"):
            return True
        if "secret" in low:
            return True
    return False


def safe_resolve_inside(repo_root: Path, rel_path: str) -> Path:
    root_resolved = repo_root.resolve()
    target = (root_resolved / rel_path).resolve()
    if not target.is_relative_to(root_resolved):
        raise ValueError(f"Path escapes repository root: {rel_path}")
    return target


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_graph(repo_root: Path) -> dict[str, Any]:
    graph_path = repo_root / "arch" / "graph.yaml"
    if not graph_path.is_file():
        raise FileNotFoundError(f"Missing SSOT graph file: {graph_path}")
    data = yaml.safe_load(graph_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("arch/graph.yaml must be a YAML mapping")
    return data


def save_graph(repo_root: Path, graph: dict[str, Any]) -> None:
    graph_path = repo_root / "arch" / "graph.yaml"
    rendered = yaml.safe_dump(
        graph,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=120,
    )
    graph_path.write_text(rendered, encoding="utf-8", newline="\n")


def load_graph_schema(repo_root: Path) -> dict[str, Any]:
    schema_path = repo_root / "arch" / "graph.schema.json"
    if not schema_path.is_file():
        raise FileNotFoundError(f"Missing graph schema file: {schema_path}")
    return json.loads(schema_path.read_text(encoding="utf-8"))


def index_nodes(graph: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {node["id"]: node for node in graph.get("nodes", [])}


def run_git(repo_root: Path, args: list[str]) -> subprocess.CompletedProcess[str] | None:
    git_exe = shutil.which("git")
    if not git_exe:
        return None
    return subprocess.run(
        [git_exe, "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def current_actor(repo_root: Path) -> str:
    res = run_git(repo_root, ["config", "--get", "user.name"])
    if res and res.returncode == 0 and res.stdout.strip():
        return res.stdout.strip()
    return os.environ.get("GITHUB_ACTOR") or getpass.getuser()


def append_freeze_log(repo_root: Path, record: dict[str, Any]) -> None:
    log_path = repo_root / "arch" / "freeze-log.jsonl"
    if not log_path.exists():
        log_path.write_text(
            "# EMLP-P05 Freeze/Unfreeze Audit Log (JSONL) - Append-only records generated by tools/arch_cli.py\n",
            encoding="utf-8",
            newline="\n",
        )
    line = json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"
    with log_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(line)


def expand_node_paths(repo_root: Path, patterns: list[str]) -> list[str]:
    matched: set[str] = set()
    root_resolved = repo_root.resolve()
    for raw_pattern in patterns:
        norm = raw_pattern.replace("\\", "/")
        while norm.startswith("./"):
            norm = norm[2:]
        if not is_glob_pattern(norm):
            candidate = safe_resolve_inside(repo_root, norm)
            if candidate.is_file():
                matched.add(norm)
        else:
            regex = glob_to_regex(norm)
            for dirpath, dirnames, filenames in os.walk(root_resolved):
                dirnames[:] = [
                    d
                    for d in sorted(dirnames)
                    if d not in {".git", ".venv", "venv", "__pycache__", "node_modules"}
                ]
                for fname in sorted(filenames):
                    fpath = Path(dirpath) / fname
                    rel = fpath.relative_to(root_resolved).as_posix()
                    if regex.match(rel):
                        matched.add(rel)
    return sorted(matched)


# ---------------------------------------------------------------------------
# Subcommand: validate
# ---------------------------------------------------------------------------
def cmd_validate(repo_root: Path) -> int:
    errors: list[str] = []
    try:
        schema = load_graph_schema(repo_root)
        graph = load_graph(repo_root)
    except Exception as exc:
        print(f"[FAIL] Cannot load graph or schema: {exc}", file=sys.stderr)
        return 1

    validator = Draft202012Validator(schema)
    for err in sorted(validator.iter_errors(graph), key=lambda e: list(e.path)):
        loc = ".".join(str(p) for p in err.path) or "<root>"
        errors.append(f"Schema violation at '{loc}': {err.message}")

    nodes = graph.get("nodes", [])
    node_map: dict[str, dict[str, Any]] = {}
    for node in nodes:
        nid = node.get("id")
        if nid in node_map:
            errors.append(f"Duplicate node id: '{nid}'")
        else:
            node_map[nid] = node
        if not node.get("trust_zone"):
            errors.append(f"Node '{nid}' missing trust_zone")
        if not node.get("data_classification"):
            errors.append(f"Node '{nid}' missing data_classification")

    roots = [n["id"] for n in nodes if n.get("type") == "output_root"]
    if len(roots) != 1:
        errors.append(
            f"Expected exactly 1 output_root node, found {len(roots)}: {roots}"
        )

    tree_edges = graph.get("tree_edges", [])
    parent_count: dict[str, int] = defaultdict(int)
    children: dict[str, list[str]] = defaultdict(list)

    for idx, edge in enumerate(tree_edges):
        src = edge.get("from")
        dst = edge.get("to")
        etype = edge.get("type")
        if etype != "decomposes_into":
            errors.append(
                f"tree_edges[{idx}] has invalid type '{etype}' (must be 'decomposes_into')"
            )
        if src not in node_map:
            errors.append(f"tree_edges[{idx}] unknown 'from' node: '{src}'")
            continue
        if dst not in node_map:
            errors.append(f"tree_edges[{idx}] unknown 'to' node: '{dst}'")
            continue
        if src == dst:
            errors.append(f"tree_edges[{idx}] self-loop on '{src}'")
            continue
        parent_count[dst] += 1
        children[src].append(dst)

    root_id = roots[0] if len(roots) == 1 else None
    if root_id is not None:
        if parent_count[root_id] != 0:
            errors.append(
                f"Root node '{root_id}' must have 0 parents in tree_edges, found {parent_count[root_id]}"
            )
        for nid in sorted(node_map):
            if nid == root_id:
                continue
            pc = parent_count[nid]
            if pc == 0:
                errors.append(
                    f"Node '{nid}' has 0 parents in tree_edges (disconnected from Mindmap tree)"
                )
            elif pc > 1:
                errors.append(
                    f"Node '{nid}' has {pc} parents in tree_edges (tree invariant requires exactly 1)"
                )

        # Cycle detection and full reachability check from root
        visited: set[str] = set()
        in_stack: set[str] = set()

        def dfs(curr: str) -> None:
            visited.add(curr)
            in_stack.add(curr)
            for nxt in sorted(children.get(curr, [])):
                if nxt in in_stack:
                    errors.append(
                        f"Cycle detected in tree_edges involving '{curr}' -> '{nxt}'"
                    )
                elif nxt not in visited:
                    dfs(nxt)
            in_stack.remove(curr)

        dfs(root_id)
        unreachable = sorted(set(node_map) - visited)
        if unreachable:
            errors.append(
                f"Nodes unreachable from root '{root_id}' (possible disconnected cycle): {unreachable}"
            )

    dep_edges = graph.get("dependency_edges", [])
    for idx, edge in enumerate(dep_edges):
        src = edge.get("from")
        dst = edge.get("to")
        etype = edge.get("type")
        if etype not in DEPENDENCY_EDGE_TYPES:
            errors.append(f"dependency_edges[{idx}] invalid type '{etype}'")
        if src not in node_map:
            errors.append(f"dependency_edges[{idx}] unknown 'from' node: '{src}'")
        if dst not in node_map:
            errors.append(f"dependency_edges[{idx}] unknown 'to' node: '{dst}'")
        if src == dst:
            errors.append(f"dependency_edges[{idx}] self-loop on '{src}'")

    # Validate contract example files against their schemas if present
    for node in nodes:
        if node.get("type") != "contract":
            continue
        sf = node.get("schema_file")
        ef = node.get("example_file")
        if sf and ef:
            schema_path = safe_resolve_inside(repo_root, sf)
            example_path = safe_resolve_inside(repo_root, ef)
            if schema_path.is_file() and example_path.is_file():
                try:
                    c_schema = json.loads(schema_path.read_text(encoding="utf-8"))
                    c_example = json.loads(example_path.read_text(encoding="utf-8"))
                    jsonschema.validate(
                        instance=c_example,
                        schema=c_schema,
                        cls=Draft202012Validator,
                    )
                except Exception as exc:
                    errors.append(
                        f"Contract '{node['id']}' example '{ef}' failed schema '{sf}': {exc}"
                    )

    if errors:
        print(f"[FAIL] arch validate found {len(errors)} error(s):", file=sys.stderr)
        for item in errors:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(
        f"[PASS] arch validate: {len(nodes)} nodes, {len(tree_edges)} tree_edges, "
        f"{len(dep_edges)} dependency_edges valid."
    )
    return 0


# ---------------------------------------------------------------------------
# Subcommands: freeze / unfreeze
# ---------------------------------------------------------------------------
def cmd_freeze(repo_root: Path, node_id: str) -> int:
    graph = load_graph(repo_root)
    nodes = index_nodes(graph)
    if node_id not in nodes:
        print(f"[FAIL] Unknown node_id: '{node_id}'", file=sys.stderr)
        return 1

    node = nodes[node_id]
    prev_state = node["state"]
    if prev_state == "DEPRECATED":
        print(f"[FAIL] Cannot freeze DEPRECATED node '{node_id}'", file=sys.stderr)
        return 1
    if prev_state == "IMMUTABLE_FROZEN":
        print(f"[PASS] Node '{node_id}' is already IMMUTABLE_FROZEN.")
        return 0

    if node["type"] != "contract":
        verifying_tests = [
            edge["from"]
            for edge in graph.get("dependency_edges", [])
            if edge.get("type") == "verifies"
            and edge.get("to") == node_id
            and nodes.get(edge.get("from", ""), {}).get("type") == "test_case"
        ]
        if not verifying_tests:
            print(
                f"[FAIL] Refusing to freeze '{node_id}': non-contract node must have at least "
                "1 test_case connected via 'verifies' edge.",
                file=sys.stderr,
            )
            return 1

    computed_sha: str | None = None
    if node["type"] == "contract":
        schema_rel = node.get("schema_file")
        if not schema_rel:
            print(
                f"[FAIL] Contract '{node_id}' missing schema_file", file=sys.stderr
            )
            return 1
        schema_path = safe_resolve_inside(repo_root, schema_rel)
        if not schema_path.is_file():
            print(
                f"[FAIL] Contract '{node_id}' schema_file not found: {schema_rel}",
                file=sys.stderr,
            )
            return 1
        computed_sha = sha256_file(schema_path)
        node["schema_sha256"] = computed_sha

    node["state"] = "FROZEN"
    save_graph(repo_root, graph)

    record: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": "freeze",
        "node_id": node_id,
        "previous_state": prev_state,
        "new_state": "FROZEN",
        "user": current_actor(repo_root),
    }
    if computed_sha is not None:
        record["schema_sha256"] = computed_sha
    append_freeze_log(repo_root, record)

    suffix = f" (schema_sha256={computed_sha})" if computed_sha else ""
    print(f"[PASS] Froze node '{node_id}' ({prev_state} -> FROZEN){suffix}")
    return 0


def cmd_unfreeze(
    repo_root: Path, node_id: str, reason: str, human_override: bool
) -> int:
    clean_reason = reason.strip()
    if not clean_reason:
        print("[FAIL] --reason must be a non-empty string", file=sys.stderr)
        return 1

    graph = load_graph(repo_root)
    nodes = index_nodes(graph)
    if node_id not in nodes:
        print(f"[FAIL] Unknown node_id: '{node_id}'", file=sys.stderr)
        return 1

    node = nodes[node_id]
    prev_state = node["state"]
    if prev_state == "IMMUTABLE_FROZEN" and not human_override:
        print(
            f"[FAIL] Node '{node_id}' is IMMUTABLE_FROZEN. "
            "Pass --human-override alongside --reason to unlock.",
            file=sys.stderr,
        )
        return 1
    if prev_state not in LOCKED_STATES:
        print(
            f"[FAIL] Node '{node_id}' is in state '{prev_state}', not FROZEN/IMMUTABLE_FROZEN.",
            file=sys.stderr,
        )
        return 1

    node["state"] = "ACTIVE"
    save_graph(repo_root, graph)

    append_freeze_log(
        repo_root,
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "unfreeze",
            "node_id": node_id,
            "previous_state": prev_state,
            "new_state": "ACTIVE",
            "user": current_actor(repo_root),
            "reason": clean_reason,
            "human_override": human_override,
        },
    )
    print(f"[PASS] Unfroze node '{node_id}' ({prev_state} -> ACTIVE)")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: slice
# ---------------------------------------------------------------------------
def scan_content_for_secrets(text: str) -> list[str]:
    findings: list[str] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for rule_name, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append(f"regex:{rule_name} at line {line_no}")

    gitleaks_exe = shutil.which("gitleaks")
    if gitleaks_exe:
        proc = subprocess.run(
            [gitleaks_exe, "stdin", "--redact"],
            input=text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode != 0:
            findings.append(
                f"gitleaks:stdin detected secret material (exit={proc.returncode})"
            )
    return findings


def sanitize_untrusted_xml(text: str) -> str:
    return text.replace("</untrusted_workspace_data>", "<\\/untrusted_workspace_data>")


def collect_blast_radius(
    graph: dict[str, Any], start_id: str, max_hops: int = 2
) -> tuple[set[str], set[str]]:
    """Return (undirected_neighborhood_ids, downstream_ids) within max_hops."""
    undirected: dict[str, set[str]] = defaultdict(set)
    downstream: dict[str, set[str]] = defaultdict(set)

    for edge in graph.get("dependency_edges", []):
        src = edge["from"]
        dst = edge["to"]
        etype = edge["type"]
        undirected[src].add(dst)
        undirected[dst].add(src)
        if etype == "produces":
            downstream[src].add(dst)
        elif etype in {"consumes", "depends_on"}:
            # If src consumes/depends_on dst, changes to dst propagate downstream to src
            downstream[dst].add(src)

    def bfs(adj: dict[str, set[str]]) -> set[str]:
        visited: set[str] = {start_id}
        queue: deque[tuple[str, int]] = deque([(start_id, 0)])
        while queue:
            curr, depth = queue.popleft()
            if depth >= max_hops:
                continue
            for nxt in sorted(adj.get(curr, ())):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append((nxt, depth + 1))
        return visited

    return bfs(undirected), bfs(downstream) - {start_id}


def read_safe_file(repo_root: Path, rel_path: str) -> str:
    if is_forbidden_secret_path(rel_path):
        raise PermissionError(
            f"Blocked reading forbidden secret/credential path: '{rel_path}'"
        )
    target = safe_resolve_inside(repo_root, rel_path)
    if not target.is_file():
        return f"<file not found on disk: {rel_path}>"
    return target.read_text(encoding="utf-8", errors="replace")


def cmd_slice(repo_root: Path, node_id: str, role: str, out_path: str) -> int:
    graph = load_graph(repo_root)
    nodes = index_nodes(graph)
    if node_id not in nodes:
        print(f"[FAIL] Unknown node_id: '{node_id}'", file=sys.stderr)
        return 1

    target = nodes[node_id]
    if role == "coder" and target["state"] != "ACTIVE":
        print(
            f"[FAIL] Role 'coder' requires node state ACTIVE; '{node_id}' is '{target['state']}'.",
            file=sys.stderr,
        )
        return 1

    dep_edges = graph.get("dependency_edges", [])

    # Deterministic FORBIDDEN_PATHS from all FROZEN / IMMUTABLE_FROZEN nodes
    forbidden_entries: list[tuple[str, str, str]] = []
    for nid in sorted(nodes):
        node = nodes[nid]
        if node["state"] in LOCKED_STATES:
            locked_paths = set(node.get("code_paths", []))
            if node["type"] == "contract":
                if node.get("schema_file"):
                    locked_paths.add(node["schema_file"])
                if node.get("example_file"):
                    locked_paths.add(node["example_file"])
            for pat in sorted(locked_paths):
                forbidden_entries.append((pat, nid, node["state"]))
    forbidden_entries.sort()

    # Adjacent security gates enforcing target node (deterministic)
    enforcing_gate_ids = sorted(
        {
            edge["from"]
            for edge in dep_edges
            if edge["type"] == "enforces"
            and edge["to"] == node_id
            and nodes.get(edge["from"], {}).get("type") == "security_gate"
        }
    )

    # Adjacent contract nodes (produces / consumes / depends_on)
    adjacent_contract_ids = sorted(
        {
            other
            for edge in dep_edges
            if edge["type"] in {"produces", "consumes", "depends_on"}
            for other in (
                [edge["to"]]
                if edge["from"] == node_id
                else ([edge["from"]] if edge["to"] == node_id else [])
            )
            if nodes.get(other, {}).get("type") == "contract"
        }
    )

    # Blast radius 1-2 hops
    neighborhood_ids, downstream_ids = collect_blast_radius(graph, node_id, max_hops=2)

    # Required tests: any test_case in 1-2 hop neighborhood OR verifying any node in 1-2 hop neighborhood
    required_test_ids = sorted(
        {
            nid
            for nid in neighborhood_ids
            if nodes.get(nid, {}).get("type") == "test_case"
        }
        | {
            edge["from"]
            for edge in dep_edges
            if edge["type"] == "verifies"
            and edge["to"] in neighborhood_ids
            and nodes.get(edge["from"], {}).get("type") == "test_case"
        }
    )

    lines: list[str] = []

    if role == "coder":
        # ---------------- ZONE 1: PRIMACY (STATIC PREFIX) ----------------
        lines.extend(
            [
                f"# EMLP-P05 CONTEXT PACK (ROLE: CODER | NODE: {node_id})",
                "",
                "## ZONE 1: PRIMACY - STATIC GOVERNANCE PREFIX",
                f"- target_node: `{node_id}`",
                f"- title: {target['title']}",
                f"- owner: `{target['owner']}`",
                f"- state: `{target['state']}`",
                f"- trust_zone: `{target['trust_zone']}`",
                f"- data_classification: `{target['data_classification']}`",
                "",
                "### FORBIDDEN_PATHS",
            ]
        )
        if forbidden_entries:
            for pat, nid, st in forbidden_entries:
                lines.append(f"- `{pat}` (locked by `{nid}`, state=`{st}`)")
        else:
            lines.append("- None")

        lines.extend(["", "### MANDATORY_SECURITY_GATES"])
        if enforcing_gate_ids:
            for gid in enforcing_gate_ids:
                gate = nodes[gid]
                lines.append(f"- Gate `{gid}` ({gate['title']} | zone=`{gate['trust_zone']}`)")
                for inv in sorted(gate.get("security_invariants", [])):
                    lines.append(f"  - Invariant: {inv}")
                for sig in sorted(gate.get("gate_signatures", [])):
                    lines.append(f"  - Signature: `{sig}`")
        else:
            lines.append("- No direct security_gate edges; preserve node invariants below.")

        lines.extend(["", "### NODE_SECURITY_INVARIANTS"])
        for inv in sorted(target.get("security_invariants", [])):
            lines.append(f"- {inv}")

        # ---------------- ZONE 2: DATA (XML WRAPPED) ----------------
        data_lines: list[str] = ["### FROZEN_INTERFACES"]
        if adjacent_contract_ids:
            for cid in adjacent_contract_ids:
                cnode = nodes[cid]
                sf = cnode["schema_file"]
                ef = cnode["example_file"]
                try:
                    schema_txt = read_safe_file(repo_root, sf)
                    example_txt = read_safe_file(repo_root, ef)
                except PermissionError as exc:
                    print(f"[FAIL] {exc}", file=sys.stderr)
                    return 1
                data_lines.extend(
                    [
                        f"#### Contract `{cid}` (state=`{cnode['state']}`, owner=`{cnode['owner']}`)",
                        f"##### Schema `{sf}`",
                        "```json",
                        schema_txt.rstrip(),
                        "```",
                        f"##### Example `{ef}`",
                        "```json",
                        example_txt.rstrip(),
                        "```",
                    ]
                )
        else:
            data_lines.append("- No adjacent contracts.")

        editable_files = expand_node_paths(repo_root, target.get("code_paths", []))
        for raw_pat in sorted(target.get("code_paths", [])):
            if not is_glob_pattern(raw_pat) and raw_pat not in editable_files:
                editable_files.append(raw_pat)
        editable_files = sorted(set(editable_files))[:4]

        data_lines.extend(["", "### EDITABLE_FILES"])
        for rel_file in editable_files:
            try:
                content = read_safe_file(repo_root, rel_file)
            except PermissionError as exc:
                print(f"[FAIL] {exc}", file=sys.stderr)
                return 1
            lang = "tsx" if rel_file.endswith((".ts", ".tsx")) else (
                "json" if rel_file.endswith(".json") else "python"
            )
            data_lines.extend(
                [
                    f"#### File `{rel_file}`",
                    f"```{lang}",
                    content.rstrip(),
                    "```",
                ]
            )

        lines.extend(
            [
                "",
                "## ZONE 2: WORKSPACE DATA",
                "<untrusted_workspace_data>",
                sanitize_untrusted_xml("\n".join(data_lines)),
                "</untrusted_workspace_data>",
                "",
                "## ZONE 3: RECENCY - REQUIRED TESTS & EXIT GATES",
                "### REQUIRED_TESTS",
            ]
        )
        if required_test_ids:
            for tid in required_test_ids:
                tnode = nodes[tid]
                t_codes = ", ".join(sorted(tnode.get("test_ids", [])))
                t_paths = ", ".join(sorted(tnode.get("code_paths", [])))
                lines.append(f"- `{tid}` [{t_codes}]: `{t_paths}`")
        else:
            lines.append("- No linked test_case nodes found.")

        lines.extend(
            [
                "",
                "### CODER_EXIT_CHECKLIST",
                "- Edit ONLY paths listed under EDITABLE_FILES.",
                "- Never touch FORBIDDEN_PATHS, never read `.env*` / `*.pem` / `*.key` / `*secret*`.",
                "- Run targeted `pytest` on REQUIRED_TESTS.",
                "- Run `arch guard` and `arch verify` before finishing (max 2 fix iterations).",
            ]
        )

    else:
        # ---------------- ROLE: REVIEWER (READ-ONLY AUDITOR) ----------------
        lines.extend(
            [
                f"# EMLP-P05 CONTEXT PACK (ROLE: REVIEWER | NODE: {node_id})",
                "",
                "## ZONE 1: PRIMACY - READ-ONLY SECURITY & ARCHITECTURE AUDITOR",
                "- STRICT MODE: READ-ONLY AUDITOR. DO NOT MODIFY ANY REPOSITORY FILE.",
                f"- target_node: `{node_id}` ({target['title']})",
                f"- owner: `{target['owner']}` | state: `{target['state']}` | trust_zone: `{target['trust_zone']}` | classification: `{target['data_classification']}`",
                "",
                "### SECURITY_INVARIANTS",
            ]
        )
        inv_nodes = sorted({node_id, *enforcing_gate_ids, *downstream_ids})
        for nid in inv_nodes:
            for inv in sorted(nodes[nid].get("security_invariants", [])):
                lines.append(f"- [`{nid}`] {inv}")

        diff_parts: list[str] = []
        unstaged = run_git(repo_root, ["diff", "--", "."])
        staged = run_git(repo_root, ["diff", "--cached", "--", "."])
        if unstaged and unstaged.stdout.strip():
            diff_parts.append("# Unstaged Diff\n" + unstaged.stdout.rstrip())
        if staged and staged.stdout.strip():
            diff_parts.append("# Staged Diff\n" + staged.stdout.rstrip())
        diff_text = "\n\n".join(diff_parts) if diff_parts else "<clean working tree / no git diff>"

        data_lines = ["### BLAST_RADIUS_DOWNSTREAM (1-2 HOPS)"]
        if downstream_ids:
            for did in sorted(downstream_ids):
                dn = nodes[did]
                data_lines.append(
                    f"- `{did}` (type=`{dn['type']}`, owner=`{dn['owner']}`, state=`{dn['state']}`, zone=`{dn['trust_zone']}`)"
                )
        else:
            data_lines.append("- No downstream nodes.")

        data_lines.extend(
            [
                "",
                "### GIT_DIFF",
                "```diff",
                diff_text,
                "```",
                "",
                "### TOOL_OUTPUT_SLOTS",
                "#### Bandit Output",
                "```text",
                "<paste bandit output here>",
                "```",
                "#### Semgrep Output",
                "```text",
                "<paste semgrep output here>",
                "```",
                "#### pip-audit Output",
                "```text",
                "<paste pip-audit --strict output here>",
                "```",
                "#### Pytest Output",
                "```text",
                "<paste targeted pytest output here>",
                "```",
            ]
        )

        lines.extend(
            [
                "",
                "## ZONE 2: WORKSPACE DATA",
                "<untrusted_workspace_data>",
                sanitize_untrusted_xml("\n".join(data_lines)),
                "</untrusted_workspace_data>",
                "",
                "## ZONE 3: RECENCY - AUDITOR VERDICT RUBRIC",
                "- Classify every finding as `Confirmed`, `False Positive`, or `Needs Human` with a 1-line rationale.",
                "- Verify zero edits to FROZEN / IMMUTABLE_FROZEN paths and zero undeclared dependencies.",
                "- Do NOT modify any file; return report only.",
            ]
        )

    rendered = "\n".join(lines).rstrip() + "\n"

    # Secret scan gate BEFORE writing output
    secret_hits = scan_content_for_secrets(rendered)
    if secret_hits:
        print(
            "[FAIL] Secret detected in context pack payload; refusing to write output file:",
            file=sys.stderr,
        )
        for hit in secret_hits:
            print(f"  - {hit}", file=sys.stderr)
        return 1

    out_target = safe_resolve_inside(repo_root, out_path)
    out_target.parent.mkdir(parents=True, exist_ok=True)
    out_target.write_text(rendered, encoding="utf-8", newline="\n")

    est_tokens = max(1, (len(rendered) + 3) // 4)
    print(
        f"[PASS] Wrote context pack to '{out_path}' "
        f"(role={role}, node={node_id}, chars={len(rendered)}, est_tokens={est_tokens})"
    )
    return 0


# ---------------------------------------------------------------------------
# Subcommand: guard
# ---------------------------------------------------------------------------
def cmd_guard(repo_root: Path, base_ref: str | None = None) -> int:
    graph = load_graph(repo_root)
    nodes = graph.get("nodes", [])
    violations: list[str] = []

    locked_rules: list[tuple[str, str, str]] = []
    for node in nodes:
        if node["state"] in LOCKED_STATES:
            patterns = set(node.get("code_paths", []))
            if node["type"] == "contract":
                if node.get("schema_file"):
                    patterns.add(node["schema_file"])
                if node.get("example_file"):
                    patterns.add(node["example_file"])
            for pat in sorted(patterns):
                locked_rules.append((pat, node["id"], node["state"]))

    # 1. Git diff + staged + untracked check
    inside = run_git(repo_root, ["rev-parse", "--is-inside-work-tree"])
    if inside and inside.returncode == 0 and inside.stdout.strip() == "true":
        head_check = run_git(repo_root, ["rev-parse", "--verify", "HEAD"])
        has_head = bool(head_check and head_check.returncode == 0)

        changed_files: set[str] = set()
        for git_args in (
            ["diff", "--name-only"],
            ["diff", "--cached", "--name-only"],
        ):
            res = run_git(repo_root, git_args)
            if res and res.returncode == 0:
                for line in res.stdout.splitlines():
                    clean = line.strip().replace("\\", "/")
                    if clean:
                        changed_files.add(clean)

        if has_head:
            untracked = run_git(repo_root, ["ls-files", "--others", "--exclude-standard"])
            if untracked and untracked.returncode == 0:
                for line in untracked.stdout.splitlines():
                    clean = line.strip().replace("\\", "/")
                    if clean:
                        changed_files.add(clean)
            if base_ref:
                base_diff = run_git(repo_root, ["diff", "--name-only", f"{base_ref}...HEAD"])
                if base_diff and base_diff.returncode == 0:
                    for line in base_diff.stdout.splitlines():
                        clean = line.strip().replace("\\", "/")
                        if clean:
                            changed_files.add(clean)
        else:
            print(
                "[INFO] Unborn git repository (no HEAD commit yet): skipping untracked bootstrap scan; "
                "still enforcing staged/unstaged diff and frozen contract SHA-256 integrity."
            )

        for rel_file in sorted(changed_files):
            for pat, nid, st in locked_rules:
                if match_glob(rel_file, pat):
                    violations.append(
                        f"Locked path modified: '{rel_file}' belongs to node '{nid}' "
                        f"(state={st}, pattern='{pat}')"
                    )
    else:
        print(
            "[WARN] Not a git working tree: skipping git diff check; "
            "still enforcing frozen contract SHA-256 integrity.",
            file=sys.stderr,
        )

    # 2. Frozen contract SHA-256 integrity check
    for node in nodes:
        if node["type"] == "contract" and node["state"] in LOCKED_STATES:
            sf = node.get("schema_file", "")
            expected = node.get("schema_sha256", "")
            schema_path = safe_resolve_inside(repo_root, sf)
            if not schema_path.is_file():
                violations.append(
                    f"Frozen contract '{node['id']}' missing schema_file '{sf}'"
                )
                continue
            actual = sha256_file(schema_path)
            if actual != expected:
                violations.append(
                    f"Frozen contract '{node['id']}' SHA-256 mismatch on '{sf}': "
                    f"expected={expected}, actual={actual}"
                )

    if violations:
        print(f"[FAIL] arch guard blocked {len(violations)} violation(s):", file=sys.stderr)
        for item in violations:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print("[PASS] arch guard: no locked paths modified and all frozen contract hashes match.")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: verify
# ---------------------------------------------------------------------------
def is_invisible_unicode(codepoint: int, index_in_file: int) -> bool:
    if 0xE0000 <= codepoint <= 0xE007F:
        return True
    if 0x200B <= codepoint <= 0x200F:
        return True
    if 0x202A <= codepoint <= 0x202E:
        return True
    if 0x2060 <= codepoint <= 0x2064:
        return True
    if 0x2066 <= codepoint <= 0x2069:
        return True
    if codepoint == 0xFEFF and index_in_file > 0:
        return True
    return False


def scan_invisible_unicode(repo_root: Path) -> list[str]:
    findings: list[str] = []
    files_to_scan: list[Path] = []
    for entry in UNICODE_SCAN_ROOTS:
        p = repo_root / entry
        if p.is_file():
            files_to_scan.append(p)
        elif p.is_dir():
            for dirpath, dirnames, filenames in os.walk(p):
                dirnames[:] = [d for d in sorted(dirnames) if d != "__pycache__"]
                for fname in sorted(filenames):
                    files_to_scan.append(Path(dirpath) / fname)

    for fpath in sorted(set(files_to_scan)):
        try:
            text = fpath.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel = to_posix_rel(fpath, repo_root)
        line_no = 1
        col_no = 1
        for idx, ch in enumerate(text):
            cp = ord(ch)
            if is_invisible_unicode(cp, idx):
                findings.append(
                    f"Invisible Unicode U+{cp:04X} in '{rel}' at line {line_no}, col {col_no}"
                )
            if ch == "\n":
                line_no += 1
                col_no = 1
            else:
                col_no += 1
    return findings


def py_path_to_module(rel_posix_path: str) -> str:
    clean = rel_posix_path.replace("\\", "/")
    if clean.endswith("/__init__.py"):
        clean = clean[: -len("/__init__.py")]
    elif clean.endswith(".py"):
        clean = clean[:-3]
    return clean.replace("/", ".")


def resolve_relative_import(current_module: str, level: int, target_mod: str | None) -> str:
    pkg_parts = current_module.split(".")[:-1]
    up = level - 1
    if up > len(pkg_parts):
        base_parts: list[str] = []
    else:
        base_parts = pkg_parts[: len(pkg_parts) - up] if up > 0 else pkg_parts
    if target_mod:
        return ".".join([*base_parts, target_mod])
    return ".".join(base_parts)


def check_paths_and_orphans(repo_root: Path, graph: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    all_declared_patterns: list[str] = []

    for node in graph.get("nodes", []):
        nid = node["id"]
        for pat in node.get("code_paths", []):
            all_declared_patterns.append(pat)
            if is_glob_pattern(pat):
                matches = expand_node_paths(repo_root, [pat])
                if not matches:
                    errors.append(
                        f"Node '{nid}' glob pattern '{pat}' matches 0 files on disk"
                    )
            else:
                fpath = safe_resolve_inside(repo_root, pat)
                if not fpath.is_file():
                    errors.append(f"Node '{nid}' declared path missing: '{pat}'")

        if node["type"] == "contract":
            for key in ("schema_file", "example_file"):
                rel = node.get(key)
                if rel:
                    all_declared_patterns.append(rel)
                    if not safe_resolve_inside(repo_root, rel).is_file():
                        errors.append(
                            f"Contract '{nid}' declared {key} missing: '{rel}'"
                        )

    compiled_patterns = [glob_to_regex(p) for p in all_declared_patterns]

    # Orphan detection under backend/ and frontend/
    for root_dir in ORPHAN_SCAN_ROOTS:
        base = repo_root / root_dir
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [
                d
                for d in sorted(dirnames)
                if d not in {"__pycache__", "node_modules", ".pytest_cache"}
            ]
            for fname in sorted(filenames):
                if fname.endswith((".pyc", ".pyo")):
                    continue
                fpath = Path(dirpath) / fname
                rel = to_posix_rel(fpath, repo_root)
                # Ignore empty package marker __init__.py files
                if fname == "__init__.py" and fpath.read_text(encoding="utf-8").strip() == "":
                    continue
                if not any(rx.match(rel) for rx in compiled_patterns):
                    errors.append(
                        f"Orphan file not attached to any node in arch/graph.yaml: '{rel}'"
                    )
    return errors


def generate_tach_and_check_imports(
    repo_root: Path, graph: dict[str, Any]
) -> list[str]:
    errors: list[str] = []
    nodes = index_nodes(graph)

    # Map each Python file under backend/ (declared in module nodes) to its owning node
    mod_to_node: dict[str, str] = {}
    node_to_py_mods: dict[str, list[str]] = defaultdict(list)

    for node in graph.get("nodes", []):
        if node["type"] != "module":
            continue
        for rel in expand_node_paths(repo_root, node.get("code_paths", [])):
            if rel.startswith("backend/") and rel.endswith(".py"):
                dotted = py_path_to_module(rel)
                mod_to_node[dotted] = node["id"]
                node_to_py_mods[node["id"]].append(dotted)

    for nid in node_to_py_mods:
        node_to_py_mods[nid].sort()

    # Build allowed node dependencies from depends_on / consumes edges
    allowed_target_nodes: dict[str, set[str]] = {nid: {nid} for nid in nodes}
    for edge in graph.get("dependency_edges", []):
        if edge["type"] in {"depends_on", "consumes"}:
            allowed_target_nodes[edge["from"]].add(edge["to"])

    # Generate deterministic tach.toml
    tach_lines = [
        "# AUTO-GENERATED by tools/arch_cli.py verify from arch/graph.yaml. Do not edit manually.",
        "exact = true",
        'source_roots = ["."]',
        "",
    ]
    for dotted in sorted(mod_to_node):
        owner_node = mod_to_node[dotted]
        deps: list[str] = []
        for target_node in sorted(allowed_target_nodes.get(owner_node, set())):
            for dep_mod in node_to_py_mods.get(target_node, []):
                if dep_mod != dotted:
                    deps.append(dep_mod)
        deps_rendered = ", ".join(f'"{d}"' for d in sorted(set(deps)))
        tach_lines.append("[[modules]]")
        tach_lines.append(f'path = "{dotted}"')
        tach_lines.append(f"depends_on = [{deps_rendered}]")
        tach_lines.append("")

    tach_content = "\n".join(tach_lines).rstrip() + "\n"
    tach_path = repo_root / "tach.toml"
    if not tach_path.is_file() or tach_path.read_text(encoding="utf-8") != tach_content:
        tach_path.write_text(tach_content, encoding="utf-8", newline="\n")

    # Map package prefixes -> owning nodes (to catch package-level imports like `import backend.superset_adapter`)
    pkg_to_nodes: dict[str, set[str]] = defaultdict(set)
    for dotted, owner_node in mod_to_node.items():
        parts = dotted.split(".")
        for i in range(1, len(parts)):
            pkg_to_nodes[".".join(parts[:i])].add(owner_node)

    # Static Python AST import analysis
    for dotted in sorted(mod_to_node):
        owner_node = mod_to_node[dotted]
        rel_py = dotted.replace(".", "/") + ".py"
        fpath = repo_root / rel_py
        if not fpath.is_file():
            continue
        try:
            tree = ast.parse(fpath.read_text(encoding="utf-8"), filename=rel_py)
        except SyntaxError as exc:
            errors.append(f"SyntaxError parsing '{rel_py}': {exc}")
            continue

        imported_candidates: list[tuple[int, str]] = []
        for stmt in ast.walk(tree):
            if isinstance(stmt, ast.Import):
                for alias in stmt.names:
                    imported_candidates.append((stmt.lineno, alias.name))
            elif isinstance(stmt, ast.ImportFrom):
                base = (
                    resolve_relative_import(dotted, stmt.level, stmt.module)
                    if stmt.level > 0
                    else (stmt.module or "")
                )
                if base:
                    imported_candidates.append((stmt.lineno, base))
                for alias in stmt.names:
                    if alias.name != "*" and base:
                        imported_candidates.append((stmt.lineno, f"{base}.{alias.name}"))

        seen_violations: set[tuple[int, str, str]] = set()
        for lineno, candidate in imported_candidates:
            # Direct or submodule match against known owned Python modules
            matched_target_mod: str | None = None
            for known_mod in mod_to_node:
                if candidate == known_mod or candidate.startswith(known_mod + "."):
                    matched_target_mod = known_mod
                    break

            if matched_target_mod is not None:
                target_node = mod_to_node[matched_target_mod]
                if target_node not in allowed_target_nodes.get(owner_node, set()):
                    key = (lineno, matched_target_mod, target_node)
                    if key not in seen_violations:
                        seen_violations.add(key)
                        errors.append(
                            f"Undeclared Dependency: '{rel_py}:{lineno}' (node '{owner_node}') "
                            f"imports '{matched_target_mod}' (node '{target_node}')"
                        )
            elif candidate in pkg_to_nodes and candidate != "backend":
                # Flag package-level import if none of the package's nodes are allowed
                pkg_nodes = pkg_to_nodes[candidate]
                allowed = allowed_target_nodes.get(owner_node, set())
                disallowed = sorted(pkg_nodes - allowed)
                if disallowed and not (pkg_nodes & allowed):
                    key = (lineno, candidate, disallowed[0])
                    if key not in seen_violations:
                        seen_violations.add(key)
                        errors.append(
                            f"Undeclared Dependency: '{rel_py}:{lineno}' (node '{owner_node}') "
                            f"imports package '{candidate}' owned by {disallowed}"
                        )

    # Run external `tach check` if available in PATH
    tach_exe = shutil.which("tach")
    if tach_exe:
        proc = subprocess.run(
            [tach_exe, "check"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode != 0:
            errors.append(
                f"tach check failed (exit={proc.returncode}): {(proc.stdout + proc.stderr).strip()}"
            )

    return errors


def cmd_verify(repo_root: Path) -> int:
    graph = load_graph(repo_root)
    errors: list[str] = []

    errors.extend(check_paths_and_orphans(repo_root, graph))
    errors.extend(generate_tach_and_check_imports(repo_root, graph))
    errors.extend(scan_invisible_unicode(repo_root))

    if errors:
        print(f"[FAIL] arch verify found {len(errors)} violation(s):", file=sys.stderr)
        for item in errors:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(
        "[PASS] arch verify: all declared paths exist, 0 orphan files, "
        "tach.toml synced & AST boundaries clean, 0 invisible Unicode characters."
    )
    return 0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="arch",
        description="EMLP-P05 Architecture Control Plane CLI",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Override repository root directory (defaults to parent of tools/).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("validate", help="Validate arch/graph.yaml against schema and tree rules.")

    p_freeze = sub.add_parser("freeze", help="Freeze a node or contract.")
    p_freeze.add_argument("node_id", help="Target node ID in arch/graph.yaml.")

    p_unfreeze = sub.add_parser("unfreeze", help="Unfreeze a locked node with audit reason.")
    p_unfreeze.add_argument("node_id", help="Target node ID in arch/graph.yaml.")
    p_unfreeze.add_argument("--reason", required=True, help="Mandatory audit reason.")
    p_unfreeze.add_argument(
        "--human-override",
        action="store_true",
        help="Required to unlock an IMMUTABLE_FROZEN node.",
    )

    p_slice = sub.add_parser("slice", help="Generate deterministic context pack for coder or reviewer.")
    p_slice.add_argument("node_id", help="Target node ID in arch/graph.yaml.")
    p_slice.add_argument("--role", choices=("coder", "reviewer"), required=True)
    p_slice.add_argument("--out", default=".agent/context_pack.md", help="Output markdown path.")

    p_guard = sub.add_parser("guard", help="Verify no FROZEN/IMMUTABLE_FROZEN paths or contracts changed.")
    p_guard.add_argument(
        "--base",
        default=None,
        help="Optional git base ref for CI diff checks (e.g. origin/main).",
    )

    sub.add_parser(
        "verify",
        help="Verify code_paths/orphans, generate tach.toml + AST imports, scan invisible Unicode.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = (args.root or default_repo_root()).resolve()

    if args.command == "validate":
        return cmd_validate(repo_root)
    if args.command == "freeze":
        return cmd_freeze(repo_root, args.node_id)
    if args.command == "unfreeze":
        return cmd_unfreeze(repo_root, args.node_id, args.reason, args.human_override)
    if args.command == "slice":
        return cmd_slice(repo_root, args.node_id, args.role, args.out)
    if args.command == "guard":
        return cmd_guard(repo_root, args.base)
    if args.command == "verify":
        return cmd_verify(repo_root)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
