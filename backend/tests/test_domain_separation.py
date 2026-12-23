"""Automated verification tests for Task 3 backend domain separation.

Covers:
1. Existing OULAD predictions still work and match legacy alias output identically.
2. New /api/oulad/* routes work with X-Domain: oulad-research and no Deprecation header.
3. Legacy /api/* OULAD aliases work with Deprecation/Link headers when enabled, and 404 when disabled.
4. All engineering prediction endpoints return HTTP 503 MODEL_NOT_VALIDATED.
5. Static AST & runtime checks proving engineering endpoints never import/load OULAD or synthetic models.
6. Unified /api/health reports separate statuses for all three domains without cross-domain conflation.
7. Legacy synthetic demo routes are gated strictly by ENABLE_LEGACY_DEMO_API.
"""

from __future__ import annotations

import ast
import io
import sys
from pathlib import Path
from unittest.mock import patch

import openpyxl
import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import database as app_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.oulad_prediction_service import oulad_prediction_service  # noqa: E402
from app.services.oulad_schema import CORE_FIELD_SPECS, STUDENT_REF_COLUMN  # noqa: E402


def _make_sample_features() -> dict:
    return {s.model_feature: s.example_value for s in CORE_FIELD_SPECS if s.example_value is not None}


def _make_template_xlsx(features: dict) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Student Data"
    ws.append([STUDENT_REF_COLUMN, *(s.excel_header for s in CORE_FIELD_SPECS)])
    ws.append(["DOM-001", *(features.get(s.model_feature) for s in CORE_FIELD_SPECS)])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "domain_sep.db"
    app_db.init_db(db_file)
    monkeypatch.setattr(app_db, "DB_PATH", db_file)
    return db_file


def test_engineering_router_has_zero_oulad_or_synthetic_imports() -> None:
    eng_path = BACKEND_DIR / "app" / "routers" / "engineering_api.py"
    tree = ast.parse(eng_path.read_text(encoding="utf-8"))
    forbidden_tokens = ("oulad", "model_service", "ml_pipeline", "joblib", "database", "xgboost", "sklearn")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not any(tok in alias.name.lower() for tok in forbidden_tokens), alias.name
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            assert not any(tok in mod.lower() for tok in forbidden_tokens), mod
            for alias in node.names:
                assert not any(tok in alias.name.lower() for tok in forbidden_tokens), alias.name


def test_engineering_endpoints_blocked_without_loading_models(isolated_db: Path) -> None:
    app = create_app(enable_oulad=False, enable_oulad_aliases=False, enable_legacy_demo=False)
    with patch.object(oulad_prediction_service, "ensure_loaded", side_effect=AssertionError("OULAD must not load!")):
        with TestClient(app) as client:
            # Unified health cleanly separates all three domains
            h = client.get("/api/health")
            assert h.status_code == 200
            hb = h.json()
            assert hb["domains"]["oulad_research"]["enabled"] is False
            assert hb["domains"]["oulad_research"]["models_loaded"] is False
            assert hb["domains"]["engineering_college"]["enabled"] is False
            assert hb["domains"]["engineering_college"]["models_validated"] is False
            assert hb["domains"]["engineering_college"]["error_code"] == "MODEL_NOT_VALIDATED"
            assert hb["domains"]["legacy_synthetic_demo"]["enabled"] is False

            # OULAD endpoints are absent when disabled
            assert client.get("/api/oulad/health").status_code == 404
            assert client.post("/api/oulad/predict", json={"student_reference": "X", "checkpoint_day": 60, "features": {}}).status_code == 404
            # Legacy demo endpoints are absent when disabled
            assert client.get("/api/schema").status_code == 404
            assert client.get("/api/batches").status_code == 404

            # Engineering metadata routes respond honestly
            eh = client.get("/api/engineering/health")
            assert eh.status_code == 200
            assert eh.headers["X-Domain"] == "engineering-college"
            assert eh.json()["models_validated"] is False
            assert eh.json()["models_loaded"] is False

            es = client.get("/api/engineering/status")
            assert es.status_code == 200
            assert es.json()["error_code"] == "MODEL_NOT_VALIDATED"
            assert all(v is False for v in es.json()["capabilities"].values())

            sc = client.get("/api/engineering/schema")
            assert sc.status_code == 200
            assert sc.json()["schema_status"] == "draft_not_finalized"
            assert sc.json()["fields"] == []

            # Every engineering prediction endpoint returns HTTP 503 MODEL_NOT_VALIDATED
            for ep in (
                "/api/engineering/subject/predict",
                "/api/engineering/semester/predict",
                "/api/engineering/combined/predict",
                "/api/engineering/bulk/predict",
            ):
                r = client.post(ep, json={"student_id": "ENG-001"})
                assert r.status_code == 503, f"{ep} -> {r.status_code}"
                assert r.headers["X-Domain"] == "engineering-college"
                detail = r.json()["detail"]
                assert detail["error_code"] == "MODEL_NOT_VALIDATED"
                assert detail["domain"] == "engineering_college"
                assert "institutional data" in detail["message"].lower()


def test_oulad_canonical_routes_and_legacy_aliases_match(isolated_db: Path) -> None:
    app = create_app(enable_oulad=True, enable_oulad_aliases=True, enable_legacy_demo=False)
    features = _make_sample_features()
    payload = {"student_reference": "DOM-001", "checkpoint_day": 60, "features": features}

    with TestClient(app) as client:
        # Health distinguishes all three domains and keeps OULAD != engineering
        h = client.get("/api/health")
        assert h.status_code == 200
        hb = h.json()
        assert hb["status"] == "ok"
        assert hb["models_loaded"] is True
        assert hb["dataset"] == "OULAD"
        assert hb["domains"]["oulad_research"]["models_loaded"] is True
        assert hb["domains"]["engineering_college"]["models_validated"] is False
        assert hb["domains"]["legacy_synthetic_demo"]["enabled"] is False

        # Canonical /api/oulad/* endpoints carry X-Domain and NO Deprecation header
        oh = client.get("/api/oulad/health")
        assert oh.status_code == 200
        assert oh.headers["X-Domain"] == "oulad-research"
        assert "Deprecation" not in oh.headers
        assert oh.json()["domain"] == "oulad_research"
        assert oh.json()["models_loaded"] is True

        omi = client.get("/api/oulad/model-info")
        assert omi.status_code == 200
        assert omi.headers["X-Domain"] == "oulad-research"
        assert omi.json()["feature_schema"]["total_model_features"] == 57

        p_new = client.post("/api/oulad/predict", json=payload)
        assert p_new.status_code == 200
        assert p_new.headers["X-Domain"] == "oulad-research"
        assert "Deprecation" not in p_new.headers

        # Legacy alias returns IDENTICAL prediction + Deprecation/Link headers
        p_old = client.post("/api/predict", json=payload)
        assert p_old.status_code == 200
        assert p_old.headers["X-Domain"] == "oulad-research"
        assert p_old.headers["Deprecation"] == "true"
        assert "/api/oulad/predict" in p_old.headers["Link"]

        pn, po = p_new.json(), p_old.json()
        assert pn["risk_status"] == po["risk_status"]
        assert pn["risk_score"] == po["risk_score"]
        assert pn["predicted_outcome"] == po["predicted_outcome"]
        assert pn["class_scores"] == po["class_scores"]

        # Model-info alias carries Deprecation header
        lmi = client.get("/api/model-info")
        assert lmi.status_code == 200
        assert lmi.headers["Deprecation"] == "true"
        assert "/api/oulad/model-info" in lmi.headers["Link"]

        # Canonical bulk template, validate, predict, export, history, detail, delete
        tpl = client.get("/api/oulad/bulk/template")
        assert tpl.status_code == 200
        assert tpl.headers["X-Domain"] == "oulad-research"

        xlsx = _make_template_xlsx(features)
        val = client.post(
            "/api/oulad/bulk/validate",
            files={"file": ("t.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"checkpoint": "60"},
        )
        assert val.status_code == 200
        vid = val.json()["validation_id"]
        vr = client.get(f"/api/oulad/bulk/validation-report/{vid}")
        assert vr.status_code == 200
        assert vr.headers["X-Domain"] == "oulad-research"

        blk = client.post(
            "/api/oulad/predict/bulk",
            files={"file": ("t.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"checkpoint": "60"},
        )
        assert blk.status_code == 200
        bid = blk.json()["batch_id"]
        assert blk.json()["results"][0]["risk_score"] == pn["risk_score"]

        exp = client.get(f"/api/oulad/bulk/{bid}/export")
        assert exp.status_code == 200
        assert exp.headers["X-Domain"] == "oulad-research"

        hist = client.get("/api/oulad/history")
        assert hist.status_code == 200
        assert hist.json()["summary"]["total_bulk_uploads"] == 1
        assert client.get(f"/api/oulad/history/{bid}").status_code == 200
        assert client.delete(f"/api/oulad/history/{bid}").status_code == 200

        # Legacy demo routes remain disabled
        assert client.get("/api/schema").status_code == 404
        assert client.post("/api/uploads/demo").status_code == 404


def test_oulad_legacy_aliases_disabled_flag(isolated_db: Path) -> None:
    app = create_app(enable_oulad=True, enable_oulad_aliases=False, enable_legacy_demo=False)
    with TestClient(app) as client:
        assert client.get("/api/oulad/health").status_code == 200
        assert client.get("/api/oulad/model-info").status_code == 200
        assert client.get("/api/model-info").status_code == 404
        assert client.post("/api/predict", json={"student_reference": "X", "checkpoint_day": 60, "features": {}}).status_code == 404
        assert client.get("/api/history").status_code == 404
        assert client.get("/api/bulk/template").status_code == 404


def test_legacy_demo_routes_controlled_by_flag(isolated_db: Path) -> None:
    app_off = create_app(enable_oulad=False, enable_oulad_aliases=False, enable_legacy_demo=False)
    with TestClient(app_off) as client:
        assert client.get("/api/schema").status_code == 404
        assert client.get("/api/batches").status_code == 404
        assert client.get("/api/health").json()["domains"]["legacy_synthetic_demo"]["enabled"] is False

    app_on = create_app(enable_oulad=False, enable_oulad_aliases=False, enable_legacy_demo=True)
    with TestClient(app_on) as client:
        h = client.get("/api/health").json()
        assert h["domains"]["legacy_synthetic_demo"]["enabled"] is True
        assert h["domains"]["legacy_synthetic_demo"]["status"] == "enabled_demo_only"
        assert h["domains"]["engineering_college"]["models_validated"] is False

        sc = client.get("/api/schema")
        assert sc.status_code == 200
        assert sc.headers["X-Domain"] == "legacy-synthetic-demo"
        assert sc.headers["Deprecation"] == "true"

        bt = client.get("/api/batches")
        assert bt.status_code == 200
        assert bt.headers["X-Domain"] == "legacy-synthetic-demo"
        assert bt.headers["Deprecation"] == "true"

        # Engineering predictions stay 503 even when legacy demo API is enabled!
        eng_p = client.post("/api/engineering/subject/predict", json={"student_id": "ENG-001"})
        assert eng_p.status_code == 503
        assert eng_p.json()["detail"]["error_code"] == "MODEL_NOT_VALIDATED"

