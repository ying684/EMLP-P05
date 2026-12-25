#!/usr/bin/env python3
"""Standardized Week 2 manual baseline timing harness for Business KPIs on Superset 6.1.0."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from statistics import mean, median
import sys
import time
from typing import Any

DEFAULT_BASELINE_PATH = (
    Path(__file__).resolve().parent.parent / "docs" / "benchmarks" / "manual_baseline_w2.json"
)
ALLOWED_OPERATORS = frozenset({"nhan", "chau"})


def load_baseline(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def recompute_summary(data: dict[str, Any]) -> dict[str, Any]:
    runs = data.get("runs", [])
    totals = [float(r["total_seconds"]) for r in runs]
    if not totals:
        data["measurement_status"] = "PROTOCOL_READY_PENDING_HUMAN_TIMING"
        data["summary"] = {
            "run_count": 0,
            "mean_seconds": None,
            "median_seconds": None,
            "min_seconds": None,
            "max_seconds": None,
            "target_auto_max_seconds_for_50pct_reduction": None,
        }
        return data

    med = round(median(totals), 2)
    data["measurement_status"] = "MEASURED"
    data["summary"] = {
        "run_count": len(totals),
        "mean_seconds": round(mean(totals), 2),
        "median_seconds": med,
        "min_seconds": round(min(totals), 2),
        "max_seconds": round(max(totals), 2),
        "target_auto_max_seconds_for_50pct_reduction": round(med * 0.5, 2),
    }
    return data


def record_run(
    path: Path,
    *,
    operator: str,
    step_durations: dict[str, float],
    notes: str = "",
) -> dict[str, Any]:
    op = operator.strip().lower()
    if op not in ALLOWED_OPERATORS:
        raise ValueError(f"Operator must be one of {sorted(ALLOWED_OPERATORS)}, got {operator!r}")

    data = load_baseline(path)
    expected_ids = [s["step_id"] for s in data["standardized_steps"]]
    missing = [sid for sid in expected_ids if sid not in step_durations]
    if missing:
        raise ValueError(f"Missing step durations for: {missing}")

    cleaned_steps: dict[str, float] = {}
    for sid in expected_ids:
        val = float(step_durations[sid])
        if val <= 0:
            raise ValueError(f"Step duration for {sid} must be > 0, got {val}")
        cleaned_steps[sid] = round(val, 2)

    run_entry = {
        "run_id": f"W2-RUN-{len(data['runs']) + 1:02d}",
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "operator": op,
        "superset_version": data.get("target_superset_version", "6.1.0"),
        "step_seconds": cleaned_steps,
        "total_seconds": round(sum(cleaned_steps.values()), 2),
        "notes": notes.strip(),
    }
    data["runs"].append(run_entry)
    recompute_summary(data)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return run_entry


def evaluate_kpi_reduction(manual_median_seconds: float, auto_seconds: float) -> dict[str, Any]:
    if manual_median_seconds <= 0 or auto_seconds < 0:
        raise ValueError("Durations must be valid positive numbers")
    reduction_pct = round(((manual_median_seconds - auto_seconds) / manual_median_seconds) * 100.0, 2)
    return {
        "manual_median_seconds": round(manual_median_seconds, 2),
        "auto_seconds": round(auto_seconds, 2),
        "reduction_pct": reduction_pct,
        "target_min_pct": 50.0,
        "kpi_passed": reduction_pct >= 50.0,
    }


def run_interactive_stopwatch(path: Path, operator: str, notes: str = "") -> dict[str, Any]:
    data = load_baseline(path)
    durations: dict[str, float] = {}
    print(f"Starting manual baseline stopwatch (operator={operator})")
    for step in data["standardized_steps"]:
        sid = step["step_id"]
        input(f"[{sid}] {step['title']} -> Press Enter to START...")
        t0 = time.monotonic()
        input(f"[{sid}] Running... Press Enter to STOP.")
        elapsed = max(0.01, time.monotonic() - t0)
        durations[sid] = round(elapsed, 2)
        print(f"  Recorded {sid}: {durations[sid]}s")
    return record_run(path, operator=operator, step_durations=durations, notes=notes)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="EMLP-P05 Week 2 manual baseline timing harness.")
    p.add_argument("--mode", choices=("interactive", "record", "report"), default="report")
    p.add_argument("--output", type=Path, default=DEFAULT_BASELINE_PATH)
    p.add_argument("--operator", default="chau")
    p.add_argument("--step-durations", default=None, help="JSON mapping of step_id -> seconds.")
    p.add_argument("--auto-seconds", type=float, default=None)
    p.add_argument("--notes", default="")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.mode == "interactive":
        entry = run_interactive_stopwatch(args.output, operator=args.operator, notes=args.notes)
        print(json.dumps(entry, indent=2))
        return 0
    if args.mode == "record":
        if not args.step_durations:
            print("[FAIL] --step-durations JSON is required in record mode", file=sys.stderr)
            return 1
        durations = json.loads(args.step_durations)
        entry = record_run(args.output, operator=args.operator, step_durations=durations, notes=args.notes)
        print(json.dumps(entry, indent=2))
        return 0

    data = load_baseline(args.output)
    out: dict[str, Any] = {
        "benchmark_id": data["benchmark_id"],
        "measurement_status": data["measurement_status"],
        "summary": data["summary"],
    }
    if args.auto_seconds is not None and data["summary"]["median_seconds"] is not None:
        out["kpi_evaluation"] = evaluate_kpi_reduction(
            float(data["summary"]["median_seconds"]), args.auto_seconds
        )
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
