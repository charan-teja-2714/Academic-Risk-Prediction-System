"""Individual student prediction and SHAP explanation endpoint."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException

from app.database import get_conn
from app.services.model_service import model_service

router = APIRouter(prefix="/api/students", tags=["students"])


@router.get("/{record_id}")
def get_student_detail(record_id: int):
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT sp.*, pb.label AS batch_label, pb.filename, pb.is_demo,
                   pb.disclaimer, pb.model_version, pb.classifier_algorithm,
                   pb.regressor_algorithm
            FROM student_predictions sp
            JOIN prediction_batches pb ON pb.batch_id = sp.batch_id
            WHERE sp.record_id = ?
            """,
            (record_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Student prediction record not found.")

    raw_features = json.loads(row["raw_features_json"])
    norm_features = json.loads(row["normalized_features_json"])
    imputed_fields = json.loads(row["imputed_fields_json"])
    imputed_set = set(imputed_fields)
    shap_info = json.loads(row["shap_explanation_json"])

    try:
        model_meta = model_service.get_model_info()["metadata"]
        display_map = model_meta.get("feature_display_map", {})
        feature_ranges = model_meta.get("feature_ranges", {})
    except Exception:
        display_map = {}
        feature_ranges = {}

    def build_clf_contributions(class_label: str) -> list[dict]:
        shap_map = shap_info["classifier_shap_values"].get(class_label, {})
        items = []
        for fname, val in shap_map.items():
            sval = round(float(val), 5)
            # For High Risk class, positive pushes toward High Risk; negative reduces risk
            if class_label == "Low":
                direction = "reduces_risk" if sval > 1e-6 else ("increases_risk" if sval < -1e-6 else "neutral")
            else:
                direction = "increases_risk" if sval > 1e-6 else ("reduces_risk" if sval < -1e-6 else "neutral")
            items.append(
                {
                    "feature": fname,
                    "display_name": display_map.get(fname, fname),
                    "raw_value": raw_features.get(fname),
                    "model_value": norm_features.get(fname),
                    "unit": feature_ranges.get(fname, {}).get("unit", ""),
                    "was_imputed": fname in imputed_set,
                    "shap_value": sval,
                    "direction": direction,
                }
            )
        items.sort(key=lambda x: abs(x["shap_value"]), reverse=True)
        return items

    contributions_by_class = {
        label: build_clf_contributions(label)
        for label in ("High", "Moderate", "Low")
    }

    high_contribs = contributions_by_class["High"]
    risk_increasing = sorted(
        [c for c in high_contribs if c["shap_value"] > 1e-5],
        key=lambda x: x["shap_value"],
        reverse=True,
    )
    risk_reducing = sorted(
        [c for c in high_contribs if c["shap_value"] < -1e-5],
        key=lambda x: x["shap_value"],
    )

    reg_contribs = []
    for fname, val in shap_info["regressor_shap_values"].items():
        sval = round(float(val), 4)
        reg_contribs.append(
            {
                "feature": fname,
                "display_name": display_map.get(fname, fname),
                "raw_value": raw_features.get(fname),
                "model_value": norm_features.get(fname),
                "unit": feature_ranges.get(fname, {}).get("unit", ""),
                "was_imputed": fname in imputed_set,
                "shap_value": sval,
                "direction": "increases_score" if sval > 1e-5 else ("reduces_score" if sval < -1e-5 else "neutral"),
            }
        )
    reg_contribs.sort(key=lambda x: abs(x["shap_value"]), reverse=True)

    return {
        "record_id": row["record_id"],
        "batch_id": row["batch_id"],
        "batch_label": row["batch_label"],
        "filename": row["filename"],
        "is_demo": bool(row["is_demo"]),
        "disclaimer": row["disclaimer"],
        "model_version": row["model_version"],
        "classifier_algorithm": row["classifier_algorithm"],
        "regressor_algorithm": row["regressor_algorithm"],
        "student_id": row["student_id"],
        "student_name": row["student_name"],
        "program": row["program"],
        "semester": row["semester"],
        "section": row["section"],
        "raw_features": raw_features,
        "normalized_features": norm_features,
        "feature_metadata": feature_ranges,
        "imputed_fields": imputed_fields,
        "predicted_final_score": row["predicted_final_score"],
        "predicted_risk_category": row["predicted_risk_category"],
        "probabilities": {
            "Low": row["prob_low"],
            "Moderate": row["prob_moderate"],
            "High": row["prob_high"],
        },
        "elevated_risk_prob": row["elevated_risk_prob"],
        "classifier_explainer": shap_info.get("classifier_explainer", "Unknown"),
        "classifier_output_unit": shap_info.get("classifier_output_unit", "log-odds"),
        "classifier_base_values": shap_info.get("classifier_base_values", {}),
        "classifier_contributions_by_class": contributions_by_class,
        "regressor_explainer": shap_info.get("regressor_explainer", "Unknown"),
        "regressor_output_unit": shap_info.get("regressor_output_unit", "score points"),
        "regressor_base_value": shap_info.get("regressor_base_value", 0.0),
        "regressor_contributions": reg_contribs,
        "risk_increasing_factors": risk_increasing,
        "risk_reducing_factors": risk_reducing,
        "created_at": row["created_at"],
    }

