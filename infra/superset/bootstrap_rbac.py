#!/usr/bin/env python3
"""Ordered, idempotent Superset 6.1.0 bootstrap: emlp_ro_bi DB -> 4 Curated Views -> Empty Public -> EMLP_EMBEDDED_GUEST."""

from __future__ import annotations

import json
import os
import sys
from typing import Any

CURATED_VIEW_NAMES: tuple[str, ...] = (
    "v_feature_store_health_no_pii",
    "v_ml_prod_predictions_daily_no_pii",
    "v_ml_prod_drift_no_pii",
    "v_biz_orders_daily_no_pii",
)
GUEST_ROLE_NAME = "EMLP_EMBEDDED_GUEST"
ANALYTICS_DB_NAME = "emlp_analytics_ro"

ALLOWED_GUEST_BASE_PERMS: tuple[tuple[str, str], ...] = (
    ("can_read", "Dashboard"),
    ("can_read", "Chart"),
    ("can_read", "Dataset"),
    ("can_read", "Database"),
    ("can_read", "EmbeddedDashboard"),
    ("can_read", "CurrentUserRestApi"),
    ("can_dashboard", "Superset"),
    ("can_explore_json", "Superset"),
    ("can_log", "Superset"),
    ("can_time_range", "Api"),
)

FORBIDDEN_GUEST_PERM_NAMES: frozenset[str] = frozenset(
    {
        "can_csv",
        "can_export_data",
        "can_export_image",
        "can_copy_clipboard",
        "can_samples",
        "can_explore",
        "can_export",
    }
)


def _build_ro_analytics_uri() -> str:
    from sqlalchemy.engine import URL

    ro_user = os.environ.get("EMLP_RO_BI_USER", "emlp_ro_bi").strip()
    if ro_user != "emlp_ro_bi":
        raise PermissionError(f"Bootstrap requires read-only role 'emlp_ro_bi', got {ro_user!r}")
    ro_pwd = os.environ.get("EMLP_RO_BI_PASSWORD", "").strip()
    if not ro_pwd:
        raise RuntimeError("EMLP_RO_BI_PASSWORD environment variable is required.")
    return str(
        URL.create(
            drivername="postgresql+psycopg2",
            username=ro_user,
            password=ro_pwd,
            host=os.environ.get("EMLP_ANALYTICS_DB_HOST", "postgres"),
            port=int(os.environ.get("EMLP_ANALYTICS_DB_PORT", "5432")),
            database=os.environ.get("EMLP_ANALYTICS_DB_NAME", "emlp_analytics"),
        )
    )


def run_bootstrap() -> dict[str, Any]:
    """Execute ordered Steps A -> B -> C -> D inside Superset 6.1.0 app context."""
    from superset.app import create_app

    app = create_app()
    with app.app_context():
        from superset.connectors.sqla.models import SqlaTable
        from superset.extensions import db, security_manager
        from superset.models.core import Database

        # ------------------------------------------------------------------
        # Step A: Register read-only PostgreSQL DB (emlp_ro_bi) & 4 Views
        # ------------------------------------------------------------------
        ro_uri = _build_ro_analytics_uri()
        database = db.session.query(Database).filter_by(database_name=ANALYTICS_DB_NAME).one_or_none()
        if database is None:
            database = Database(database_name=ANALYTICS_DB_NAME)
            db.session.add(database)

        database.set_sqlalchemy_uri(ro_uri)
        database.expose_in_sqllab = False
        database.allow_ctas = False
        database.allow_cvas = False
        database.allow_dml = False
        database.allow_run_async = False
        database.allow_file_upload = False
        db.session.commit()

        datasets_info: dict[str, dict[str, Any]] = {}
        datasource_perms: list[str] = []
        for view_name in CURATED_VIEW_NAMES:
            table = (
                db.session.query(SqlaTable)
                .filter_by(database_id=database.id, schema="public", table_name=view_name)
                .one_or_none()
            )
            if table is None:
                table = SqlaTable(
                    database_id=database.id,
                    schema="public",
                    table_name=view_name,
                )
                db.session.add(table)
                db.session.flush()
            table.fetch_metadata()
            db.session.commit()
            perm_str = table.get_perm()
            security_manager.add_permission_view_menu("datasource_access", perm_str)
            db.session.commit()
            datasource_perms.append(perm_str)
            datasets_info[view_name] = {"id": int(table.id), "perm": perm_str}

        # ------------------------------------------------------------------
        # Step B: Empty ALL permissions from the Public role
        # ------------------------------------------------------------------
        public_role = security_manager.find_role("Public")
        if public_role is None:
            raise RuntimeError("Superset role 'Public' not found; run 'superset init' first.")
        public_role.permissions = []
        db.session.commit()

        # ------------------------------------------------------------------
        # Step C: Create blank role EMLP_EMBEDDED_GUEST (NEVER clone Gamma)
        # ------------------------------------------------------------------
        guest_role = security_manager.find_role(GUEST_ROLE_NAME)
        if guest_role is None:
            guest_role = security_manager.add_role(GUEST_ROLE_NAME)
        guest_role.permissions = []
        db.session.commit()

        granted_pvms = []
        missing_pvms: list[tuple[str, str]] = []
        for perm_name, view_menu_name in ALLOWED_GUEST_BASE_PERMS:
            pvm = security_manager.find_permission_view_menu(perm_name, view_menu_name)
            if pvm is None:
                missing_pvms.append((perm_name, view_menu_name))
            else:
                granted_pvms.append(pvm)

        if missing_pvms:
            raise RuntimeError(f"Missing expected Superset 6.1.0 permissions: {missing_pvms}")

        for ds_perm in datasource_perms:
            pvm = security_manager.find_permission_view_menu("datasource_access", ds_perm)
            if pvm is None:
                raise RuntimeError(f"Missing datasource_access permission for {ds_perm!r}")
            granted_pvms.append(pvm)

        guest_role.permissions = granted_pvms
        db.session.commit()

        # ------------------------------------------------------------------
        # Step D: Automated RBAC Verification Assertions
        # ------------------------------------------------------------------
        db.session.refresh(public_role)
        db.session.refresh(guest_role)

        if len(public_role.permissions) != 0:
            raise RuntimeError(
                f"Role 'Public' MUST have 0 permissions, found {len(public_role.permissions)}"
            )

        guest_pairs = sorted(
            (pvm.permission.name, pvm.view_menu.name) for pvm in guest_role.permissions
        )
        guest_perm_names = {p for p, _vm in guest_pairs}
        forbidden_hits = sorted(FORBIDDEN_GUEST_PERM_NAMES.intersection(guest_perm_names))
        if forbidden_hits:
            raise RuntimeError(
                f"Role '{GUEST_ROLE_NAME}' holds forbidden permissions: {forbidden_hits}"
            )

        sqllab_hits = [
            (p, vm) for p, vm in guest_pairs if "sqllab" in vm.lower() or "sql_lab" in p.lower()
        ]
        if sqllab_hits:
            raise RuntimeError(f"Role '{GUEST_ROLE_NAME}' holds SQLLab permissions: {sqllab_hits}")

        actual_ds_perms = sorted(vm for p, vm in guest_pairs if p == "datasource_access")
        expected_ds_perms = sorted(datasource_perms)
        if actual_ds_perms != expected_ds_perms:
            raise RuntimeError(
                f"Role '{GUEST_ROLE_NAME}' datasource_access mismatch: "
                f"actual={actual_ds_perms}, expected={expected_ds_perms}"
            )

        expected_base = sorted(ALLOWED_GUEST_BASE_PERMS)
        actual_base = sorted((p, vm) for p, vm in guest_pairs if p != "datasource_access")
        if actual_base != expected_base:
            raise RuntimeError(
                f"Role '{GUEST_ROLE_NAME}' base allowlist mismatch: "
                f"actual={actual_base}, expected={expected_base}"
            )

        return {
            "status": "ok",
            "database_id": int(database.id),
            "database_name": ANALYTICS_DB_NAME,
            "datasets": datasets_info,
            "public_role_permission_count": len(public_role.permissions),
            "guest_role_name": GUEST_ROLE_NAME,
            "guest_role_permission_count": len(guest_pairs),
            "guest_role_permissions": guest_pairs,
        }


def main() -> int:
    result = run_bootstrap()
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
