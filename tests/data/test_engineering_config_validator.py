"""Unit tests for the Engineering Institution Configuration Validator (v0.3.0-draft).

Covers:
- Valid draft example file and valid complete active fixture.
- All 16 cross-field invariants (INV-01 through INV-16).
- Checksum canonicalization & mismatch rejection.
- FormatChecker() date/date-time enforcement.
- Unsafe missing-data policies, missing mandatory fields, and unknown values.
- Typed override $defs validation (ltpMetadata, subjectRuleOverride, offeringPolicyOverride).
- Strict isolation from OULAD (AST import check) and require_valid_active() safety gate.
"""

from __future__ import annotations

import ast
import copy
import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.data.engineering_college.config_validator import (  # noqa: E402
    compute_canonical_config_checksum,
    validate_assignment_ranges_non_overlapping,
    validate_config_file,
    validate_institution_config,
    validate_typed_json_payload,
)

EXAMPLE_CONFIG_PATH = PROJECT_ROOT / "config" / "engineering_institution_config.example.json"


def _make_valid_active_config() -> dict:
    """Create a small, generic, structurally valid active config fixture (no real institution rules)."""
    cfg = json.loads(EXAMPLE_CONFIG_PATH.read_text(encoding="utf-8"))
    cfg["schema_meta"].update(
        {
            "config_mode": "active",
            "example_only": False,
            "effective_from_date": "2027-07-01",
            "approved_by_role": "academic_council",
            "approved_at": "2027-06-15T10:00:00Z",
        }
    )
    cfg["institution"]["data_retention_days"] = 1825
    cfg["academic_regulation"]["effective_from_admission_year"] = 2027
    cfg["academic_regulation"]["effective_to_admission_year"] = 2031
    cfg["academic_calendar"]["nominal_instruction_weeks_per_term"] = 16
    cfg["academic_calendar"]["default_grading_lag_grace_days"] = 7
    cfg["credit_structure"].update(
        {
            "min_credits_per_term": 16,
            "max_credits_per_term": 26,
            "max_subject_credits": 6,
            "uses_ltp_structure": True,
        }
    )
    for st in cfg["credit_structure"]["subject_types"]:
        st["has_external_exam"] = st["code"] != "audit"
        st["blocks_promotion_if_failed"] = st["code"] != "audit"

    # Populate weights strictly summing to 100% (internal=40, external=60; 0+0 for audit)
    cfg["assessment_patterns"]["theory"].update(
        {"internal_weight_pct": 40, "external_weight_pct": 60, "internal_max_marks": 40, "external_max_marks": 60}
    )
    theory_comps = [
        {"component_code": "INT_1", "category": "internal_exam", "max_score": 20, "weight_within_internal_pct": 25, "weight_within_total_pct": 10, "is_external_final": False, "is_mandatory": True, "min_pass_pct": None, "aggregation_rule": "best_k_of_n", "best_of_group": "INTS", "best_k": 1, "scaling_target": None},
        {"component_code": "INT_2", "category": "internal_exam", "max_score": 20, "weight_within_internal_pct": 25, "weight_within_total_pct": 10, "is_external_final": False, "is_mandatory": True, "min_pass_pct": None, "aggregation_rule": "best_k_of_n", "best_of_group": "INTS", "best_k": 1, "scaling_target": None},
        {"component_code": "ASG_1", "category": "assignment", "max_score": 10, "weight_within_internal_pct": 25, "weight_within_total_pct": 10, "is_external_final": False, "is_mandatory": False, "min_pass_pct": None, "aggregation_rule": "drop_lowest", "best_of_group": "ASGS", "best_k": None, "scaling_target": None},
        {"component_code": "ASG_2", "category": "assignment", "max_score": 10, "weight_within_internal_pct": 25, "weight_within_total_pct": 10, "is_external_final": False, "is_mandatory": False, "min_pass_pct": None, "aggregation_rule": "drop_lowest", "best_of_group": "ASGS", "best_k": None, "scaling_target": None},
        {"component_code": "END_TERM", "category": "external_exam", "max_score": 60, "weight_within_internal_pct": 0, "weight_within_total_pct": 60, "is_external_final": True, "is_mandatory": True, "min_pass_pct": 35, "aggregation_rule": "sum", "best_of_group": None, "best_k": None, "scaling_target": None},
    ]
    cfg["assessment_patterns"]["theory"]["components"] = theory_comps

    for pat_name in ("laboratory", "hybrid", "project"):
        pat = cfg["assessment_patterns"][pat_name]
        pat.update({"internal_weight_pct": 40, "external_weight_pct": 60, "internal_max_marks": 40, "external_max_marks": 60})
        non_ext = [c for c in pat["components"] if not c["is_external_final"]]
        ext = [c for c in pat["components"] if c["is_external_final"]]
        for c in non_ext:
            c.update({"max_score": 40, "weight_within_internal_pct": 100.0 / len(non_ext), "weight_within_total_pct": 40.0 / len(non_ext)})
        for c in ext:
            c.update({"max_score": 60, "weight_within_internal_pct": 0, "weight_within_total_pct": 60.0 / len(ext)})

    cfg["assessment_patterns"]["audit"].update(
        {"internal_weight_pct": 0, "external_weight_pct": 0, "internal_max_marks": 0, "external_max_marks": 0}
    )
    cfg["assessment_patterns"]["audit"]["components"][0]["max_score"] = None

    cfg["attendance_policy"].update(
        {
            "lab_tracked_separately": False,
            "minimum_pct_for_eligibility": 75,
            "condonation_band_min_pct": 65,
            "approved_leave_counts_as_present": False,
            "medical_exemption_supported": True,
            "detention_rule_enabled": True,
        }
    )
    cfg["grading_system"].update(
        {
            "scale_type": "gpa_10",
            "scale_max": 10,
            "grade_bands": [
                {"grade_label": "FAIL", "min_pct": 0, "max_pct": 39.99, "grade_point": 0, "is_pass": False, "is_excluded_from_sgpa": False},
                {"grade_label": "PASS", "min_pct": 40, "max_pct": 69.99, "grade_point": 6, "is_pass": True, "is_excluded_from_sgpa": False},
                {"grade_label": "HIGH", "min_pct": 70, "max_pct": 100, "grade_point": 10, "is_pass": True, "is_excluded_from_sgpa": False},
            ],
        }
    )
    cfg["pass_criteria"].update(
        {
            "min_internal_pct": 35,
            "min_external_pct": 35,
            "min_combined_pct": 40,
            "separate_theory_and_lab_pass": True,
            "backlog_replacement_policy": "replace_if_higher",
        }
    )
    for cp in cfg["prediction_checkpoints"]:
        cp["min_data_completeness_warning_pct"] = 70
    cfg["missing_value_policy"].update(
        {
            "treat_absent_as_zero_in_score_aggregates": True,
            "missing_graded_at_policy": "exclude_from_cutoff_snapshot",
            "unknown_condonation_feature_policy": "exclude_from_snapshot",
        }
    )
    cfg["schema_meta"]["config_checksum_sha256"] = compute_canonical_config_checksum(cfg)
    return cfg


def _resign(cfg: dict) -> dict:
    cfg["schema_meta"]["config_checksum_sha256"] = compute_canonical_config_checksum(cfg)
    return cfg


def _codes(result) -> set[str]:
    return {e.code for e in result.errors}


def test_validator_has_zero_oulad_or_ml_imports() -> None:
    src = PROJECT_ROOT / "backend" / "src" / "data" / "engineering_college" / "config_validator.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))
    forbidden = ("oulad", "ml_pipeline", "xgboost", "sklearn", "shap", "joblib", "groq", "openrouter")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                assert not any(f in a.name.lower() for f in forbidden), a.name
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            assert not any(f in mod.lower() for f in forbidden), mod


def test_valid_draft_example_passes_with_warnings_and_cannot_promote() -> None:
    res = validate_config_file(EXAMPLE_CONFIG_PATH)
    assert res.is_valid is True
    assert res.config_mode == "draft"
    assert res.errors == []
    assert any(w.code == "DRAFT_MODE_NOT_ACTIVE" for w in res.warnings)
    assert any(w.code == "INV16_DEFERRED_ENTITY_RUNTIME_CHECK" for w in res.warnings)
    assert len(res.invariants_checked) == 15
    assert res.deferred_invariants == ["INV-16"]
    with pytest.raises(ValueError, match="Draft configurations are never auto-promoted"):
        res.require_valid_active()


def test_valid_active_fixture_passes() -> None:
    cfg = _make_valid_active_config()
    res = validate_institution_config(cfg)
    assert res.is_valid is True, [e.to_dict() for e in res.errors]
    assert res.config_mode == "active"
    assert res.checksum_computed == cfg["schema_meta"]["config_checksum_sha256"]
    res.require_valid_active()
    assert "does NOT constitute institutional approval" in res.to_dict()["approval_notice"]


def test_inv01_inv02_inv03_inv04_assessment_weights() -> None:
    c1 = _make_valid_active_config()
    c1["assessment_patterns"]["theory"]["internal_weight_pct"] = 50
    c1["assessment_patterns"]["theory"]["external_weight_pct"] = 60
    assert "INV01_PATTERN_WEIGHT_SUM" in _codes(validate_institution_config(_resign(c1)))

    c2 = _make_valid_active_config()
    c2["assessment_patterns"]["theory"]["components"][0]["weight_within_internal_pct"] = 10
    assert "INV02_INTERNAL_WEIGHT_SUM" in _codes(validate_institution_config(_resign(c2)))

    c3 = _make_valid_active_config()
    c3["assessment_patterns"]["theory"]["components"][4]["weight_within_total_pct"] = 40
    assert "INV03_TOTAL_WEIGHT_SUM" in _codes(validate_institution_config(_resign(c3)))

    c4 = _make_valid_active_config()
    c4["assessment_patterns"]["theory"]["components"][4]["weight_within_internal_pct"] = 20
    assert "INV04_EXTERNAL_NONZERO_INTERNAL_WEIGHT" in _codes(validate_institution_config(_resign(c4)))


def test_inv05_grade_bands_edge_cases() -> None:
    # Gap
    c_gap = _make_valid_active_config()
    c_gap["grading_system"]["grade_bands"][1]["min_pct"] = 45
    assert "INV05_GRADE_BAND_GAP" in _codes(validate_institution_config(_resign(c_gap)))

    # Overlap
    c_ov = _make_valid_active_config()
    c_ov["grading_system"]["grade_bands"][1]["min_pct"] = 35
    assert "INV05_GRADE_BAND_OVERLAP" in _codes(validate_institution_config(_resign(c_ov)))

    # Reversed min > max
    c_rev = _make_valid_active_config()
    c_rev["grading_system"]["grade_bands"][0]["min_pct"] = 20
    c_rev["grading_system"]["grade_bands"][0]["max_pct"] = 10
    assert "INV05_GRADE_BAND_REVERSED" in _codes(validate_institution_config(_resign(c_rev)))

    # Exceeds scale_max
    c_gp = _make_valid_active_config()
    c_gp["grading_system"]["grade_bands"][2]["grade_point"] = 12
    assert "INV05_GRADE_POINT_EXCEEDS_SCALE" in _codes(validate_institution_config(_resign(c_gp)))

    # Duplicate label
    c_dup = _make_valid_active_config()
    c_dup["grading_system"]["grade_bands"][1]["grade_label"] = "FAIL"
    assert "INV05_DUPLICATE_GRADE_LABEL" in _codes(validate_institution_config(_resign(c_dup)))

    # Missing coverage at 0 / 100
    c_cov = _make_valid_active_config()
    c_cov["grading_system"]["grade_bands"][0]["min_pct"] = 5
    c_cov["grading_system"]["grade_bands"][2]["max_pct"] = 95
    codes = _codes(validate_institution_config(_resign(c_cov)))
    assert "INV05_GRADE_COVERAGE_START" in codes
    assert "INV05_GRADE_COVERAGE_END" in codes


def test_inv06_inv07_inv08_ranges() -> None:
    c6 = _make_valid_active_config()
    c6["attendance_policy"]["condonation_band_min_pct"] = 85
    c6["attendance_policy"]["minimum_pct_for_eligibility"] = 75
    assert "INV06_CONDONATION_GT_MIN" in _codes(validate_institution_config(_resign(c6)))

    c7a = _make_valid_active_config()
    c7a["credit_structure"]["min_credits_per_term"] = 30
    c7a["credit_structure"]["max_credits_per_term"] = 20
    assert "INV07_MIN_CREDITS_GT_MAX" in _codes(validate_institution_config(_resign(c7a)))

    c7b = _make_valid_active_config()
    c7b["credit_structure"]["max_subject_credits"] = 40
    assert "INV07_SUBJECT_CREDITS_GT_TERM_MAX" in _codes(validate_institution_config(_resign(c7b)))

    c8 = _make_valid_active_config()
    c8["academic_regulation"]["effective_from_admission_year"] = 2027
    c8["academic_regulation"]["effective_to_admission_year"] = 2024
    assert "INV08_ADMISSION_YEAR_REVERSED" in _codes(validate_institution_config(_resign(c8)))


def test_inv09_inv10_best_k_and_drop_lowest() -> None:
    c9 = _make_valid_active_config()
    c9["assessment_patterns"]["theory"]["components"][0]["best_k"] = 5
    assert "INV09_BEST_K_OUT_OF_RANGE" in _codes(validate_institution_config(_resign(c9)))

    c9_null = _make_valid_active_config()
    c9_null["assessment_patterns"]["theory"]["components"][0]["best_k"] = None
    assert "INV09_BEST_K_MISSING" in _codes(validate_institution_config(_resign(c9_null)))

    c10 = _make_valid_active_config()
    # Remove second assignment component so group size drops to 1
    c10["assessment_patterns"]["theory"]["components"].pop(3)
    c10["assessment_patterns"]["theory"]["components"][2]["weight_within_internal_pct"] = 50
    c10["assessment_patterns"]["theory"]["components"][2]["weight_within_total_pct"] = 20
    assert "INV10_DROP_LOWEST_INSUFFICIENT_COMPONENTS" in _codes(validate_institution_config(_resign(c10)))


def test_inv11_inv12_inv13_calendar_checkpoints_subject_types() -> None:
    c11 = _make_valid_active_config()
    c11["academic_calendar"]["term_labels"] = ["odd"]
    assert "INV11_TERM_LABELS_COUNT_MISMATCH" in _codes(validate_institution_config(_resign(c11)))

    c12_dup = _make_valid_active_config()
    c12_dup["prediction_checkpoints"].append(copy.deepcopy(c12_dup["prediction_checkpoints"][0]))
    codes = _codes(validate_institution_config(_resign(c12_dup)))
    assert "INV12_DUPLICATE_CHECKPOINT_CODE" in codes
    assert "INV12_DUPLICATE_SEQUENCE_ORDER" in codes

    c12_off = _make_valid_active_config()
    c12_off["prediction_checkpoints"][0]["timing_mode"] = "relative_days"
    c12_off["prediction_checkpoints"][0]["offset_value"] = None
    assert "INV12_MISSING_RELATIVE_OFFSET" in _codes(validate_institution_config(_resign(c12_off)))

    c13_dup = _make_valid_active_config()
    c13_dup["credit_structure"]["subject_types"].append(copy.deepcopy(c13_dup["credit_structure"]["subject_types"][0]))
    assert "INV13_DUPLICATE_SUBJECT_TYPE" in _codes(validate_institution_config(_resign(c13_dup)))

    c13_miss = _make_valid_active_config()
    c13_miss["credit_structure"]["subject_types"] = [
        st for st in c13_miss["credit_structure"]["subject_types"] if st["code"] != "hybrid"
    ]
    assert "INV13_PATTERN_TYPE_MISSING" in _codes(validate_institution_config(_resign(c13_miss)))


def test_inv14_unsafe_missing_data_policies_and_unknown_values() -> None:
    c14 = _make_valid_active_config()
    c14["missing_value_policy"]["never_impute_pending_or_unrecorded_as_zero"] = False
    c14["missing_value_policy"]["exclude_exempt_from_completion_denominator"] = False
    c14["missing_value_policy"]["missing_graded_at_policy"] = "include_with_warning_if_scheduled_before_cutoff"
    c14["missing_value_policy"]["unknown_condonation_feature_policy"] = "include_with_warning"
    c14["missing_value_policy"]["allowed_attempt_statuses"] = ["exempt"]
    codes = _codes(validate_institution_config(_resign(c14)))
    assert "INV14_UNSAFE_ZERO_IMPUTATION" in codes
    assert "INV14_UNSAFE_EXEMPT_DENOMINATOR" in codes
    assert "INV14_UNSAFE_MISSING_GRADED_AT_POLICY" in codes
    assert "INV14_UNSAFE_UNKNOWN_CONDONATION_POLICY" in codes
    assert "INV14_MISSING_ATTEMPT_STATUSES" in codes

    # Unknown value & extra key rejected by JSON Schema
    c_unk = _make_valid_active_config()
    c_unk["unexpected_key"] = True
    c_unk["grading_system"]["non_numeric_grades"] = ["not_allowed"]
    res = validate_institution_config(c_unk)
    assert res.is_valid is False
    assert "JSON_SCHEMA_VALIDATION_ERROR" in _codes(res)


def test_inv15_checksum_and_format_checker_and_missing_fields() -> None:
    # Tampered checksum
    c_bad = _make_valid_active_config()
    c_bad["schema_meta"]["config_checksum_sha256"] = "0" * 64
    res = validate_institution_config(c_bad)
    assert res.is_valid is False
    assert "INV15_CHECKSUM_MISMATCH" in _codes(res)
    with pytest.raises(ValueError, match="failed validation"):
        res.require_valid_active()

    # Invalid date/time caught strictly via FormatChecker()
    c_dt = _make_valid_active_config()
    c_dt["schema_meta"]["effective_from_date"] = "not-a-date"
    c_dt["schema_meta"]["approved_at"] = "invalid-ts"
    res_dt = validate_institution_config(_resign(c_dt))
    assert res_dt.is_valid is False
    assert any("not-a-date" in e.message or "effective_from_date" in e.field_path for e in res_dt.errors)

    # Missing mandatory top-level section
    c_miss = _make_valid_active_config()
    del c_miss["pass_criteria"]
    res_miss = validate_institution_config(c_miss)
    assert res_miss.is_valid is False
    assert any("pass_criteria" in e.message for e in res_miss.errors)


def test_inv16_assignment_non_overlap_helper() -> None:
    ok_rows = [
        {"institution_id": "I1", "student_key": "S1", "effective_from_seq": 1, "effective_to_seq": 2},
        {"institution_id": "I1", "student_key": "S1", "effective_from_seq": 3, "effective_to_seq": None},
        {"institution_id": "I2", "student_key": "S1", "effective_from_seq": 1, "effective_to_seq": None},
    ]
    assert validate_assignment_ranges_non_overlapping(ok_rows) == []

    bad_rows = [
        {"institution_id": "I1", "student_key": "S1", "effective_from_seq": 1, "effective_to_seq": 4},
        {"institution_id": "I1", "student_key": "S1", "effective_from_seq": 3, "effective_to_seq": 6},
        {"institution_id": "I1", "student_key": "S2", "effective_from_seq": 5, "effective_to_seq": 2},
    ]
    issues = validate_assignment_ranges_non_overlapping(bad_rows)
    codes = {i.code for i in issues}
    assert "INV16_ASSIGNMENT_OVERLAP" in codes
    assert "INV16_ASSIGNMENT_REVERSED_RANGE" in codes


def test_typed_json_override_validators() -> None:
    assert validate_typed_json_payload("ltpMetadata", {"lecture_hours_per_week": 3, "tutorial_hours_per_week": 1, "practical_hours_per_week": 2}) == []
    assert len(validate_typed_json_payload("ltpMetadata", {"lecture_hours_per_week": 3, "extra": 1})) > 0
    assert validate_typed_json_payload("subjectRuleOverride", {"min_combined_pct": 45, "override_reason": "special lab"}) == []
    assert len(validate_typed_json_payload("offeringPolicyOverride", {"minimum_pct_for_eligibility": 120})) > 0
    with pytest.raises(ValueError, match="Unknown schema definition"):
        validate_typed_json_payload("nonExistent", {})  # type: ignore[arg-type]


def test_validate_config_file_error_handling(tmp_path: Path) -> None:
    missing = validate_config_file(tmp_path / "missing.json")
    assert missing.is_valid is False
    assert "FILE_NOT_FOUND" in _codes(missing)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    parsed = validate_config_file(bad_json)
    assert parsed.is_valid is False
    assert "JSON_PARSE_ERROR" in _codes(parsed)

