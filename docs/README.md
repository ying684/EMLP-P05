# EMLP-P05 Documentation (Phase 0.5 — v3 Standard)

Phase 0.5 synchronizes the Control Plane SSOT (`arch/graph.yaml`), upgrades all 3 boundary JSON Schemas to Draft 2020-12 `v1.1.0` (`contracts/`), freezes the early Drift PSI/KS PostgreSQL 15+ DDL & mock seed contract (`db/migrations/001_drift_and_seed_contract.sql`), and introduces automated PDF report generation with a JSON round-trip verification gate (`scripts/build_report_v3_pdf.py`).

- **Architecture SSOT:** `arch/graph.yaml` and `arch/graph.schema.json`
- **Boundary Contracts v1.1.0:**
  - `contracts/data_profile.v1.1.0.schema.json` + `contracts/examples/data_profile.v1.1.0.example.json`
  - `contracts/dashboard_spec.v1.1.0.schema.json` + `contracts/examples/dashboard_spec.v1.1.0.example.json`
  - `contracts/embed_publish_spec.v1.1.0.schema.json` + `contracts/examples/embed_publish_spec.v1.1.0.example.json`
- **Drift DDL & Seed Contract:** `db/migrations/001_drift_and_seed_contract.sql`
- **Report v3 Source & Output:** `docs/report_v3/report_v3_content.md` -> `docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf`
- **Technical Audit Record:** `docs/EMLP_P05_TECHNICAL_AUDIT_REPORT.md`
- **CLI Orchestrator:** `tools/arch_cli.py`
