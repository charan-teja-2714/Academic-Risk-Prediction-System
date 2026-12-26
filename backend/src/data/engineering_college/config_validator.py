"""Institution & regulation configuration validator for the Engineering College domain.

Validates:
1. Structural JSON Schema rules using Draft 2020-12 with FormatChecker() ALWAYS enabled.
2. All 16 cross-field invariants documented in docs/engineering_college_data_schema.md
   (INV-01 through INV-15 on static config JSON, plus standalone row-level helper for
   deferred INV-16 student_academic_assignments non-overlap enforcement).

Safety guarantees:
- Strictly independent of OULAD (zero imports from oulad_* or ml_pipeline).
- Never converts draft configurations into active configurations.
- Never silently fills missing academic rules or assumes institution-specific defaults.
- Never treats structural validity as institutional approval or ML model readiness.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from jsonschema import Draft202012Validator, FormatChecker

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_SCHEMA_PATH = PROJECT_ROOT / "config" / "engineering_institution_config.schema.json"

ALL_PATTERN_NAMES: tuple[str, ...] = ("theory", "laboratory", "hybrid", "project", "audit")
REQUIRED_ATTEMPT_STATUSES: frozenset[str] = frozenset(
    {"scored", "absent", "pending_grading", "missing_unrecorded"}
)
REQUIRED_ATTENDANCE_STATUSES: frozenset[str] = frozenset({"recorded", "missing_unrecorded"})
REQUIRED_CONDONATION_STATUSES: frozenset[str] = frozenset(
    {"raw_pre_condonation", "condoned_adjusted", "unknown"}
)
WEIGHT_TOLERANCE = 0.01
GRADE_GAP_TOLERANCE = 0.011  # allows 39.99 -> 40.00 inclusive centesimal bands

Severity = Literal["error", "warning"]
TypedDefName = Literal["ltpMetadata", "subjectRuleOverride", "offeringPolicyOverride"]

STATIC_INVARIANTS: tuple[str, ...] = tuple(f"INV-{i:02d}" for i in range(1, 16))
DEFERRED_INVARIANTS: tuple[str, ...] = ("INV-16",)


@dataclass(frozen=True)
class ValidationIssue:
    field_path: str
    code: str
    message: str
    severity: Severity

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class ConfigValidationResult:
    is_valid: bool
    config_mode: str
    errors: list[ValidationIssue]
    warnings: list[ValidationIssue]
    validated_at: str
    schema_version: str
    checksum_computed: str | None = None
    invariants_checked: list[str] = field(default_factory=list)
    deferred_invariants: list[str] = field(default_factory=list)
    approval_notice: str = (
        "Validation checks technical schema and invariant compliance only — it does NOT "
        "constitute institutional approval, real data verification, or model readiness."
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "config_mode": self.config_mode,
            "errors": [e.to_dict() for e in self.errors],
            "warnings": [w.to_dict() for w in self.warnings],
            "validated_at": self.validated_at,
            "schema_version": self.schema_version,
            "checksum_computed": self.checksum_computed,
            "invariants_checked": list(self.invariants_checked),
            "deferred_invariants": list(self.deferred_invariants),
            "approval_notice": self.approval_notice,
        }

    def require_valid_active(self) -> None:
        """Raise ValueError unless config_mode == 'active' and zero validation errors exist."""
        if self.config_mode != "active":
            raise ValueError(
                f"Active configuration required, got config_mode={self.config_mode!r}. "
                "Draft configurations are never auto-promoted to active."
            )
        if not self.is_valid:
            codes = ", ".join(e.code for e in self.errors[:8])
            raise ValueError(
                f"Active configuration failed validation with {len(self.errors)} error(s): {codes}"
            )


def load_config_schema(schema_path: Path | None = None) -> dict[str, Any]:
    """Load and meta-validate the Draft 2020-12 engineering institution config schema."""
    target = Path(schema_path) if schema_path else DEFAULT_SCHEMA_PATH
    with target.open("r", encoding="utf-8") as handle:
        schema = json.load(handle)
    Draft202012Validator.check_schema(schema)
    return schema


def compute_canonical_config_checksum(config: dict[str, Any]) -> str:
    """Compute lowercase SHA-256 of canonical JSON excluding schema_meta.config_checksum_sha256."""
    payload = copy.deepcopy(config)
    meta = payload.get("schema_meta")
    if isinstance(meta, dict):
        meta.pop("config_checksum_sha256", None)
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _format_json_path(path_parts: Any) -> str:
    if not path_parts:
        return "$"
    out = "$"
    for part in path_parts:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}"
    return out


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _missing_severity(is_active: bool) -> Severity:
    return "error" if is_active else "warning"


def validate_typed_json_payload(
    def_name: TypedDefName,
    payload: dict[str, Any],
    schema_path: Path | None = None,
) -> list[ValidationIssue]:
    """Validate an entity JSON metadata/override column against its $defs schema."""
    schema = load_config_schema(schema_path)
    if def_name not in schema.get("$defs", {}):
        raise ValueError(f"Unknown schema definition: {def_name!r}")
    sub_schema = {
        "$schema": schema["$schema"],
        "$defs": schema["$defs"],
        "$ref": f"#/$defs/{def_name}",
    }
    validator = Draft202012Validator(sub_schema, format_checker=FormatChecker())
    issues: list[ValidationIssue] = []
    for err in sorted(validator.iter_errors(payload), key=lambda e: list(e.absolute_path)):
        issues.append(
            ValidationIssue(
                field_path=_format_json_path(err.absolute_path),
                code=f"TYPED_JSON_{def_name.upper()}_INVALID",
                message=err.message,
                severity="error",
            )
        )
    return issues


def validate_assignment_ranges_non_overlapping(
    assignments: list[dict[str, Any]],
) -> list[ValidationIssue]:
    """Standalone validator for deferred INV-16 (student_academic_assignments non-overlap).

    Each assignment dict expects:
      - institution_id: str
      - student_key: str
      - assignment_id: str (optional label)
      - effective_from_seq: int
      - effective_to_seq: int | None (None means open-ended/current)
    """
    issues: list[ValidationIssue] = []
    grouped: dict[tuple[str, str], list[tuple[int, dict[str, Any]]]] = defaultdict(list)

    for idx, row in enumerate(assignments):
        inst = row.get("institution_id")
        stu = row.get("student_key")
        start = row.get("effective_from_seq")
        end = row.get("effective_to_seq")
        path = f"assignments[{idx}]"
        if not inst or not stu or not isinstance(start, int) or isinstance(start, bool):
            issues.append(
                ValidationIssue(
                    field_path=path,
                    code="INV16_ASSIGNMENT_MISSING_FIELDS",
                    message="Assignment requires institution_id, student_key, and integer effective_from_seq.",
                    severity="error",
                )
            )
            continue
        if end is not None and (not isinstance(end, int) or isinstance(end, bool)):
            issues.append(
                ValidationIssue(
                    field_path=f"{path}.effective_to_seq",
                    code="INV16_ASSIGNMENT_INVALID_END_SEQ",
                    message="effective_to_seq must be an integer or null (open-ended).",
                    severity="error",
                )
            )
            continue
        if end is not None and end < start:
            issues.append(
                ValidationIssue(
                    field_path=path,
                    code="INV16_ASSIGNMENT_REVERSED_RANGE",
                    message=f"effective_to_seq ({end}) cannot be less than effective_from_seq ({start}).",
                    severity="error",
                )
            )
            continue
        grouped[(str(inst), str(stu))].append((idx, row))

    for (inst, stu), items in grouped.items():
        ordered = sorted(
            items,
            key=lambda pair: (
                int(pair[1]["effective_from_seq"]),
                float("inf") if pair[1].get("effective_to_seq") is None else int(pair[1]["effective_to_seq"]),
            ),
        )
        prev_idx, prev = ordered[0]
        prev_end = float("inf") if prev.get("effective_to_seq") is None else int(prev["effective_to_seq"])
        for cur_idx, cur in ordered[1:]:
            cur_start = int(cur["effective_from_seq"])
            if cur_start <= prev_end:
                issues.append(
                    ValidationIssue(
                        field_path=f"assignments[{cur_idx}]",
                        code="INV16_ASSIGNMENT_OVERLAP",
                        message=(
                            f"Overlapping term range for ({inst}, {stu}) between assignments[{prev_idx}] "
                            f"and assignments[{cur_idx}] (cur start {cur_start} <= prev end "
                            f"{'open' if prev_end == float('inf') else int(prev_end)})."
                        ),
                        severity="error",
                    )
                )
            cur_end = float("inf") if cur.get("effective_to_seq") is None else int(cur["effective_to_seq"])
            if cur_end > prev_end:
                prev_idx, prev_end = cur_idx, cur_end
    return issues


def _run_cross_field_invariants(
    config: dict[str, Any],
    is_active: bool,
    errors: list[ValidationIssue],
    warnings: list[ValidationIssue],
) -> str | None:
    def emit(severity: Severity, path: str, code: str, msg: str) -> None:
        item = ValidationIssue(field_path=path, code=code, message=msg, severity=severity)
        if severity == "error":
            errors.append(item)
        else:
            warnings.append(item)

    miss_sev = _missing_severity(is_active)

    # --- INV-01, INV-02, INV-03, INV-04, INV-09, INV-10 ---
    patterns = config.get("assessment_patterns")
    if isinstance(patterns, dict):
        for pat_name, pat in patterns.items():
            if not isinstance(pat, dict):
                continue
            p_base = f"$.assessment_patterns.{pat_name}"
            iw = pat.get("internal_weight_pct")
            ew = pat.get("external_weight_pct")
            is_audit = pat_name == "audit"

            # INV-01: internal_weight_pct + external_weight_pct == 100 (or 0+0 for audit)
            if _is_number(iw) and _is_number(ew):
                expected = 0.0 if is_audit else 100.0
                if abs((float(iw) + float(ew)) - expected) > WEIGHT_TOLERANCE:
                    emit(
                        "error",
                        p_base,
                        "INV01_PATTERN_WEIGHT_SUM",
                        f"internal_weight_pct ({iw}) + external_weight_pct ({ew}) must equal {expected:g} for '{pat_name}'.",
                    )
            else:
                emit(
                    miss_sev,
                    p_base,
                    "INV01_WEIGHT_MISSING",
                    f"Cannot verify INV-01 for '{pat_name}': internal_weight_pct or external_weight_pct is missing.",
                )

            components = pat.get("components")
            if not isinstance(components, list):
                continue

            # INV-04: is_external_final == true => weight_within_internal_pct == 0
            for c_idx, comp in enumerate(components):
                if not isinstance(comp, dict):
                    continue
                c_path = f"{p_base}.components[{c_idx}]"
                if comp.get("is_external_final") is True:
                    w_int = comp.get("weight_within_internal_pct")
                    if _is_number(w_int) and abs(float(w_int)) > WEIGHT_TOLERANCE:
                        emit(
                            "error",
                            f"{c_path}.weight_within_internal_pct",
                            "INV04_EXTERNAL_NONZERO_INTERNAL_WEIGHT",
                            f"External final component must have weight_within_internal_pct == 0 (got {w_int}).",
                        )

            # INV-02: sum(weight_within_internal_pct) across non-external components == 100 (0 for audit)
            non_ext = [
                c for c in components if isinstance(c, dict) and c.get("is_external_final") is False
            ]
            if non_ext:
                w_ints = [c.get("weight_within_internal_pct") for c in non_ext]
                if all(_is_number(v) for v in w_ints):
                    expected_int = 0.0 if is_audit else 100.0
                    total_int = sum(float(v) for v in w_ints)
                    if abs(total_int - expected_int) > WEIGHT_TOLERANCE:
                        emit(
                            "error",
                            f"{p_base}.components",
                            "INV02_INTERNAL_WEIGHT_SUM",
                            f"Sum of weight_within_internal_pct across non-external components must equal {expected_int:g} (got {total_int:g}).",
                        )
                else:
                    emit(
                        miss_sev,
                        f"{p_base}.components",
                        "INV02_INTERNAL_WEIGHT_MISSING",
                        f"Cannot verify INV-02 for '{pat_name}': one or more non-external components lack weight_within_internal_pct.",
                    )
            elif not is_audit:
                emit(
                    miss_sev,
                    f"{p_base}.components",
                    "INV02_NO_INTERNAL_COMPONENTS",
                    f"Non-audit pattern '{pat_name}' has no non-external components to verify INV-02.",
                )

            # INV-03: sum(weight_within_total_pct) across all components == 100 (0 for audit)
            if components:
                w_tots = [c.get("weight_within_total_pct") for c in components if isinstance(c, dict)]
                if all(_is_number(v) for v in w_tots):
                    expected_tot = 0.0 if is_audit else 100.0
                    total_all = sum(float(v) for v in w_tots)
                    if abs(total_all - expected_tot) > WEIGHT_TOLERANCE:
                        emit(
                            "error",
                            f"{p_base}.components",
                            "INV03_TOTAL_WEIGHT_SUM",
                            f"Sum of weight_within_total_pct across all components must equal {expected_tot:g} (got {total_all:g}).",
                        )
                else:
                    emit(
                        miss_sev,
                        f"{p_base}.components",
                        "INV03_TOTAL_WEIGHT_MISSING",
                        f"Cannot verify INV-03 for '{pat_name}': one or more components lack weight_within_total_pct.",
                    )
            elif not is_audit:
                emit(
                    miss_sev,
                    f"{p_base}.components",
                    "INV03_NO_COMPONENTS",
                    f"Non-audit pattern '{pat_name}' has no components to verify INV-03.",
                )

            # INV-09 & INV-10: group-based best_k_of_n / drop_lowest rules
            group_counts = Counter(
                c.get("best_of_group")
                for c in components
                if isinstance(c, dict) and isinstance(c.get("best_of_group"), str) and c.get("best_of_group").strip()
            )
            for c_idx, comp in enumerate(components):
                if not isinstance(comp, dict):
                    continue
                c_path = f"{p_base}.components[{c_idx}]"
                rule = comp.get("aggregation_rule")
                grp = comp.get("best_of_group")
                best_k = comp.get("best_k")

                if rule == "best_k_of_n":
                    if not isinstance(grp, str) or not grp.strip():
                        emit(
                            "error",
                            f"{c_path}.best_of_group",
                            "INV09_BEST_K_GROUP_MISSING",
                            "aggregation_rule='best_k_of_n' requires a non-empty best_of_group.",
                        )
                    if not isinstance(best_k, int) or isinstance(best_k, bool):
                        emit(
                            miss_sev,
                            f"{c_path}.best_k",
                            "INV09_BEST_K_MISSING",
                            "aggregation_rule='best_k_of_n' requires integer best_k.",
                        )
                    elif isinstance(grp, str) and grp.strip():
                        cnt = group_counts.get(grp, 0)
                        if best_k < 1 or best_k > cnt:
                            emit(
                                "error",
                                f"{c_path}.best_k",
                                "INV09_BEST_K_OUT_OF_RANGE",
                                f"best_k ({best_k}) must satisfy 1 <= best_k <= count(components in '{grp}' = {cnt}).",
                            )
                elif rule == "drop_lowest":
                    if not isinstance(grp, str) or not grp.strip():
                        emit(
                            "error",
                            f"{c_path}.best_of_group",
                            "INV10_DROP_LOWEST_GROUP_MISSING",
                            "aggregation_rule='drop_lowest' requires a non-empty best_of_group.",
                        )
                    else:
                        cnt = group_counts.get(grp, 0)
                        if cnt < 2:
                            emit(
                                miss_sev,
                                f"{c_path}.best_of_group",
                                "INV10_DROP_LOWEST_INSUFFICIENT_COMPONENTS",
                                f"aggregation_rule='drop_lowest' on group '{grp}' requires >= 2 components (found {cnt}).",
                            )

    # --- INV-05: grade_bands contiguous [0, 100], non-overlapping, unique labels, <= scale_max ---
    grading = config.get("grading_system")
    if isinstance(grading, dict):
        scale_max = grading.get("scale_max")
        bands = grading.get("grade_bands")
        if not isinstance(bands, list) or len(bands) == 0:
            emit(
                miss_sev,
                "$.grading_system.grade_bands",
                "INV05_GRADE_BANDS_MISSING",
                "Cannot verify INV-05: grade_bands is empty or missing.",
            )
        else:
            seen_labels: set[str] = set()
            valid_ranges: list[tuple[float, float, int, str]] = []
            for b_idx, band in enumerate(bands):
                if not isinstance(band, dict):
                    continue
                b_path = f"$.grading_system.grade_bands[{b_idx}]"
                lbl = band.get("grade_label")
                lo = band.get("min_pct")
                hi = band.get("max_pct")
                gp = band.get("grade_point")
                if isinstance(lbl, str):
                    if lbl in seen_labels:
                        emit(
                            "error",
                            f"{b_path}.grade_label",
                            "INV05_DUPLICATE_GRADE_LABEL",
                            f"Duplicate grade_label '{lbl}' in grade_bands.",
                        )
                    seen_labels.add(lbl)
                if _is_number(lo) and _is_number(hi):
                    if float(lo) > float(hi):
                        emit(
                            "error",
                            b_path,
                            "INV05_GRADE_BAND_REVERSED",
                            f"grade_band '{lbl}' has min_pct ({lo}) > max_pct ({hi}).",
                        )
                    else:
                        valid_ranges.append((float(lo), float(hi), b_idx, str(lbl)))
                if _is_number(gp):
                    if _is_number(scale_max):
                        if float(gp) > float(scale_max):
                            emit(
                                "error",
                                f"{b_path}.grade_point",
                                "INV05_GRADE_POINT_EXCEEDS_SCALE",
                                f"grade_point ({gp}) exceeds grading_system.scale_max ({scale_max}).",
                            )
                    else:
                        emit(
                            miss_sev,
                            f"{b_path}.grade_point",
                            "INV05_SCALE_MAX_MISSING",
                            "Cannot verify grade_point <= scale_max because scale_max is missing.",
                        )

            if valid_ranges:
                valid_ranges.sort(key=lambda t: (t[0], t[1]))
                if valid_ranges[0][0] > GRADE_GAP_TOLERANCE:
                    emit(
                        "error",
                        "$.grading_system.grade_bands",
                        "INV05_GRADE_COVERAGE_START",
                        f"grade_bands must begin at 0 (lowest min_pct is {valid_ranges[0][0]}).",
                    )
                if valid_ranges[-1][1] < 100.0 - GRADE_GAP_TOLERANCE:
                    emit(
                        "error",
                        "$.grading_system.grade_bands",
                        "INV05_GRADE_COVERAGE_END",
                        f"grade_bands must cover up to 100 (highest max_pct is {valid_ranges[-1][1]}).",
                    )
                prev_hi = valid_ranges[0][1]
                prev_lbl = valid_ranges[0][3]
                for cur_lo, cur_hi, cur_idx, cur_lbl in valid_ranges[1:]:
                    if cur_lo <= prev_hi:
                        emit(
                            "error",
                            f"$.grading_system.grade_bands[{cur_idx}]",
                            "INV05_GRADE_BAND_OVERLAP",
                            f"grade_band '{cur_lbl}' (min {cur_lo}) overlaps '{prev_lbl}' (max {prev_hi}).",
                        )
                    elif cur_lo - prev_hi > GRADE_GAP_TOLERANCE:
                        emit(
                            "error",
                            f"$.grading_system.grade_bands[{cur_idx}]",
                            "INV05_GRADE_BAND_GAP",
                            f"Gap between grade_band '{prev_lbl}' (max {prev_hi}) and '{cur_lbl}' (min {cur_lo}).",
                        )
                    prev_hi = max(prev_hi, cur_hi)
                    prev_lbl = cur_lbl

    # --- INV-06: condonation_band_min_pct <= minimum_pct_for_eligibility <= 100 ---
    att = config.get("attendance_policy")
    if isinstance(att, dict):
        cond = att.get("condonation_band_min_pct")
        min_att = att.get("minimum_pct_for_eligibility")
        if _is_number(cond) and _is_number(min_att):
            if float(cond) > float(min_att):
                emit(
                    "error",
                    "$.attendance_policy.condonation_band_min_pct",
                    "INV06_CONDONATION_GT_MIN",
                    f"condonation_band_min_pct ({cond}) cannot exceed minimum_pct_for_eligibility ({min_att}).",
                )
        elif _is_number(cond) and not _is_number(min_att):
            emit(
                miss_sev,
                "$.attendance_policy.minimum_pct_for_eligibility",
                "INV06_MIN_ATTENDANCE_MISSING",
                "Cannot verify INV-06: condonation_band_min_pct is set but minimum_pct_for_eligibility is missing.",
            )
        elif not _is_number(min_att):
            emit(
                miss_sev,
                "$.attendance_policy.minimum_pct_for_eligibility",
                "INV06_MIN_ATTENDANCE_MISSING",
                "Cannot verify INV-06: minimum_pct_for_eligibility is missing.",
            )

    # --- INV-07: min_credits_per_term <= max_credits_per_term and max_subject_credits <= max_credits_per_term ---
    cred = config.get("credit_structure")
    if isinstance(cred, dict):
        c_min = cred.get("min_credits_per_term")
        c_max = cred.get("max_credits_per_term")
        s_max = cred.get("max_subject_credits")
        if _is_number(c_min) and _is_number(c_max):
            if float(c_min) > float(c_max):
                emit(
                    "error",
                    "$.credit_structure.min_credits_per_term",
                    "INV07_MIN_CREDITS_GT_MAX",
                    f"min_credits_per_term ({c_min}) cannot exceed max_credits_per_term ({c_max}).",
                )
        else:
            emit(
                miss_sev,
                "$.credit_structure",
                "INV07_TERM_CREDITS_MISSING",
                "Cannot verify INV-07: min_credits_per_term or max_credits_per_term is missing.",
            )
        if _is_number(s_max) and _is_number(c_max):
            if float(s_max) > float(c_max):
                emit(
                    "error",
                    "$.credit_structure.max_subject_credits",
                    "INV07_SUBJECT_CREDITS_GT_TERM_MAX",
                    f"max_subject_credits ({s_max}) cannot exceed max_credits_per_term ({c_max}).",
                )
        elif not _is_number(s_max):
            emit(
                miss_sev,
                "$.credit_structure.max_subject_credits",
                "INV07_SUBJECT_CREDITS_MISSING",
                "Cannot verify INV-07: max_subject_credits is missing.",
            )

        # --- INV-13: unique subject_types codes & every pattern represented ---
        stypes = cred.get("subject_types")
        if isinstance(stypes, list):
            codes = [st.get("code") for st in stypes if isinstance(st, dict) and isinstance(st.get("code"), str)]
            dups = sorted(k for k, cnt in Counter(codes).items() if cnt > 1)
            if dups:
                emit(
                    "error",
                    "$.credit_structure.subject_types",
                    "INV13_DUPLICATE_SUBJECT_TYPE",
                    f"Duplicate subject_type code(s): {', '.join(dups)}.",
                )
            missing_pats = sorted(set(ALL_PATTERN_NAMES) - set(codes))
            if missing_pats:
                emit(
                    miss_sev,
                    "$.credit_structure.subject_types",
                    "INV13_PATTERN_TYPE_MISSING",
                    f"Assessment pattern(s) missing from credit_structure.subject_types: {', '.join(missing_pats)}.",
                )

    # --- INV-08: effective_to_admission_year >= effective_from_admission_year ---
    reg = config.get("academic_regulation")
    if isinstance(reg, dict):
        y_from = reg.get("effective_from_admission_year")
        y_to = reg.get("effective_to_admission_year")
        if _is_number(y_from) and _is_number(y_to):
            if int(y_to) < int(y_from):
                emit(
                    "error",
                    "$.academic_regulation.effective_to_admission_year",
                    "INV08_ADMISSION_YEAR_REVERSED",
                    f"effective_to_admission_year ({y_to}) cannot precede effective_from_admission_year ({y_from}).",
                )
        elif _is_number(y_to) and not _is_number(y_from):
            emit(
                miss_sev,
                "$.academic_regulation.effective_from_admission_year",
                "INV08_FROM_YEAR_MISSING",
                "effective_to_admission_year is set without effective_from_admission_year.",
            )
        elif not _is_number(y_from):
            emit(
                miss_sev,
                "$.academic_regulation.effective_from_admission_year",
                "INV08_FROM_YEAR_MISSING",
                "effective_from_admission_year is missing.",
            )

    # --- INV-11: len(term_labels) == terms_per_academic_year ---
    cal = config.get("academic_calendar")
    if isinstance(cal, dict):
        t_cnt = cal.get("terms_per_academic_year")
        t_lbls = cal.get("term_labels")
        if isinstance(t_cnt, int) and not isinstance(t_cnt, bool) and isinstance(t_lbls, list):
            if len(t_lbls) != t_cnt:
                emit(
                    "error",
                    "$.academic_calendar.term_labels",
                    "INV11_TERM_LABELS_COUNT_MISMATCH",
                    f"len(term_labels) ({len(t_lbls)}) must equal terms_per_academic_year ({t_cnt}).",
                )

    # --- INV-12: prediction_checkpoints unique codes, strictly ascending sequence per scope, offset >= 1 ---
    cps = config.get("prediction_checkpoints")
    if isinstance(cps, list):
        seen_codes: set[str] = set()
        seqs_by_scope: dict[str, list[tuple[int, str]]] = {"subject": [], "semester": []}
        for idx, cp in enumerate(cps):
            if not isinstance(cp, dict):
                continue
            cp_path = f"$.prediction_checkpoints[{idx}]"
            code = cp.get("checkpoint_code")
            scope = cp.get("scope")
            seq = cp.get("sequence_order")
            timing = cp.get("timing_mode")
            offset = cp.get("offset_value")

            if isinstance(code, str):
                if code in seen_codes:
                    emit(
                        "error",
                        f"{cp_path}.checkpoint_code",
                        "INV12_DUPLICATE_CHECKPOINT_CODE",
                        f"Duplicate checkpoint_code '{code}'.",
                    )
                seen_codes.add(code)

            if timing in {"relative_days", "relative_weeks"}:
                if not isinstance(offset, int) or isinstance(offset, bool) or offset < 1:
                    emit(
                        "error",
                        f"{cp_path}.offset_value",
                        "INV12_MISSING_RELATIVE_OFFSET",
                        f"timing_mode='{timing}' requires integer offset_value >= 1.",
                    )

            if isinstance(seq, int) and not isinstance(seq, bool):
                if scope == "subject":
                    seqs_by_scope["subject"].append((seq, str(code)))
                elif scope == "semester":
                    seqs_by_scope["semester"].append((seq, str(code)))
                elif scope == "both":
                    seqs_by_scope["subject"].append((seq, str(code)))
                    seqs_by_scope["semester"].append((seq, str(code)))

        for sc_name, seq_pairs in seqs_by_scope.items():
            # Strictly ascending unique sequence numbers within each effective scope
            seq_counts = Counter(s for s, _ in seq_pairs)
            dup_seqs = sorted(s for s, c in seq_counts.items() if c > 1)
            if dup_seqs:
                emit(
                    "error",
                    "$.prediction_checkpoints",
                    "INV12_DUPLICATE_SEQUENCE_ORDER",
                    f"Duplicate sequence_order value(s) {dup_seqs} within scope '{sc_name}'.",
                )

    # --- INV-14: missing_value_policy required status enums & safe policies ---
    mvp = config.get("missing_value_policy")
    if isinstance(mvp, dict):
        att_st = set(mvp.get("allowed_attempt_statuses") or [])
        miss_att_st = sorted(REQUIRED_ATTEMPT_STATUSES - att_st)
        if miss_att_st:
            emit(
                "error",
                "$.missing_value_policy.allowed_attempt_statuses",
                "INV14_MISSING_ATTEMPT_STATUSES",
                f"Missing required attempt status value(s): {', '.join(miss_att_st)}.",
            )
        atnd_st = set(mvp.get("allowed_attendance_statuses") or [])
        miss_atnd_st = sorted(REQUIRED_ATTENDANCE_STATUSES - atnd_st)
        if miss_atnd_st:
            emit(
                "error",
                "$.missing_value_policy.allowed_attendance_statuses",
                "INV14_MISSING_ATTENDANCE_STATUSES",
                f"Missing required attendance status value(s): {', '.join(miss_atnd_st)}.",
            )
        cond_st = set(mvp.get("allowed_condonation_statuses") or [])
        miss_cond_st = sorted(REQUIRED_CONDONATION_STATUSES - cond_st)
        if miss_cond_st:
            emit(
                "error",
                "$.missing_value_policy.allowed_condonation_statuses",
                "INV14_MISSING_CONDONATION_STATUSES",
                f"Missing required condonation status value(s): {', '.join(miss_cond_st)}.",
            )
        if mvp.get("never_impute_pending_or_unrecorded_as_zero") is not True:
            emit(
                "error",
                "$.missing_value_policy.never_impute_pending_or_unrecorded_as_zero",
                "INV14_UNSAFE_ZERO_IMPUTATION",
                "never_impute_pending_or_unrecorded_as_zero must be true.",
            )
        if mvp.get("exclude_exempt_from_completion_denominator") is not True:
            emit(
                "error",
                "$.missing_value_policy.exclude_exempt_from_completion_denominator",
                "INV14_UNSAFE_EXEMPT_DENOMINATOR",
                "exclude_exempt_from_completion_denominator must be true.",
            )
        if is_active:
            if mvp.get("missing_graded_at_policy") != "exclude_from_cutoff_snapshot":
                emit(
                    "error",
                    "$.missing_value_policy.missing_graded_at_policy",
                    "INV14_UNSAFE_MISSING_GRADED_AT_POLICY",
                    "Active mode requires missing_graded_at_policy='exclude_from_cutoff_snapshot'.",
                )
            if mvp.get("unknown_condonation_feature_policy") != "exclude_from_snapshot":
                emit(
                    "error",
                    "$.missing_value_policy.unknown_condonation_feature_policy",
                    "INV14_UNSAFE_UNKNOWN_CONDONATION_POLICY",
                    "Active mode requires unknown_condonation_feature_policy='exclude_from_snapshot'.",
                )
        elif mvp.get("missing_graded_at_policy") != "exclude_from_cutoff_snapshot":
            emit(
                "warning",
                "$.missing_value_policy.missing_graded_at_policy",
                "INV14_DRAFT_NON_STRICT_GRADED_AT_POLICY",
                "Draft uses non-strict missing_graded_at_policy; active configs require 'exclude_from_cutoff_snapshot'.",
            )

    # --- INV-15: canonical lowercase SHA-256 checksum ---
    checksum_computed: str | None = None
    meta = config.get("schema_meta")
    if isinstance(meta, dict):
        checksum_computed = compute_canonical_config_checksum(config)
        declared = meta.get("config_checksum_sha256")
        if declared is None:
            emit(
                miss_sev,
                "$.schema_meta.config_checksum_sha256",
                "INV15_CHECKSUM_MISSING",
                f"config_checksum_sha256 is missing (computed canonical checksum: {checksum_computed}).",
            )
        elif not isinstance(declared, str) or declared != checksum_computed:
            emit(
                "error",
                "$.schema_meta.config_checksum_sha256",
                "INV15_CHECKSUM_MISMATCH",
                "Declared config_checksum_sha256 does not match canonical lowercase SHA-256 of configuration.",
            )

    # --- INV-16: deferred runtime dataset invariant (explicitly reported, never silently skipped) ---
    warnings.append(
        ValidationIssue(
            field_path="$.deferred.student_academic_assignments",
            code="INV16_DEFERRED_ENTITY_RUNTIME_CHECK",
            message=(
                "INV-16 (non-overlapping student_academic_assignments term ranges) applies to "
                "deferred Phase 4 dataset rows, not static regulation JSON. Use "
                "validate_assignment_ranges_non_overlapping() during ingestion (and PostgreSQL "
                "EXCLUDE USING gist in production)."
            ),
            severity="warning",
        )
    )

    return checksum_computed


def validate_institution_config(
    config: dict[str, Any],
    schema_path: Path | None = None,
) -> ConfigValidationResult:
    """Validate an institution/regulation config dict (Draft 2020-12 + FormatChecker + 16 invariants)."""
    validated_at = datetime.now(timezone.utc).isoformat()
    if not isinstance(config, dict):
        return ConfigValidationResult(
            is_valid=False,
            config_mode="unknown",
            errors=[
                ValidationIssue(
                    field_path="$",
                    code="CONFIG_NOT_OBJECT",
                    message="Configuration payload must be a JSON object.",
                    severity="error",
                )
            ],
            warnings=[],
            validated_at=validated_at,
            schema_version="unknown",
            invariants_checked=[],
            deferred_invariants=list(DEFERRED_INVARIANTS),
        )

    schema = load_config_schema(schema_path)
    meta = config.get("schema_meta") if isinstance(config.get("schema_meta"), dict) else {}
    config_mode = str(meta.get("config_mode", "unknown"))
    schema_version = str(meta.get("config_schema_version", "unknown"))
    is_active = config_mode == "active"

    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []

    # 1. Structural JSON Schema Draft 2020-12 validation (FormatChecker ALWAYS enabled)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    for err in sorted(validator.iter_errors(config), key=lambda e: [str(p) for p in e.absolute_path]):
        errors.append(
            ValidationIssue(
                field_path=_format_json_path(err.absolute_path),
                code="JSON_SCHEMA_VALIDATION_ERROR",
                message=err.message,
                severity="error",
            )
        )

    # 2. All cross-field invariants (INV-01..INV-15 executed; INV-16 explicitly reported deferred)
    checksum_computed = _run_cross_field_invariants(
        config=config,
        is_active=is_active,
        errors=errors,
        warnings=warnings,
    )

    if config_mode == "draft":
        warnings.append(
            ValidationIssue(
                field_path="$.schema_meta.config_mode",
                code="DRAFT_MODE_NOT_ACTIVE",
                message="Draft configurations are for development only and are never auto-promoted to active.",
                severity="warning",
            )
        )

    return ConfigValidationResult(
        is_valid=len(errors) == 0,
        config_mode=config_mode,
        errors=errors,
        warnings=warnings,
        validated_at=validated_at,
        schema_version=schema_version,
        checksum_computed=checksum_computed,
        invariants_checked=list(STATIC_INVARIANTS),
        deferred_invariants=list(DEFERRED_INVARIANTS),
    )


def validate_config_file(
    config_path: Path,
    schema_path: Path | None = None,
) -> ConfigValidationResult:
    """Safely load a JSON configuration file and validate it without mutating the file."""
    validated_at = datetime.now(timezone.utc).isoformat()
    target = Path(config_path)
    if not target.is_file():
        return ConfigValidationResult(
            is_valid=False,
            config_mode="unknown",
            errors=[
                ValidationIssue(
                    field_path="$",
                    code="FILE_NOT_FOUND",
                    message=f"Configuration file not found: {target}",
                    severity="error",
                )
            ],
            warnings=[],
            validated_at=validated_at,
            schema_version="unknown",
            invariants_checked=[],
            deferred_invariants=list(DEFERRED_INVARIANTS),
        )
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return ConfigValidationResult(
            is_valid=False,
            config_mode="unknown",
            errors=[
                ValidationIssue(
                    field_path="$",
                    code="JSON_PARSE_ERROR",
                    message=f"Invalid JSON syntax: {exc.msg} (line {exc.lineno}, col {exc.colno}).",
                    severity="error",
                )
            ],
            warnings=[],
            validated_at=validated_at,
            schema_version="unknown",
            invariants_checked=[],
            deferred_invariants=list(DEFERRED_INVARIANTS),
        )
    return validate_institution_config(raw, schema_path=schema_path)

