# Engineering Institution Configuration Validator — Developer Guide

**Module:** `backend/src/data/engineering_college/config_validator.py`  
**Schema:** [engineering_institution_config.schema.json](../config/engineering_institution_config.schema.json) (JSON Schema Draft 2020-12)  
**Example Draft:** [engineering_institution_config.example.json](../config/engineering_institution_config.example.json) (`v0.3.0-draft`)  
**Unit Tests:** [test_engineering_config_validator.py](../tests/data/test_engineering_config_validator.py)

> **Isolation & Safety Notice:** This module is strictly isolated from OULAD, synthetic demo models, FastAPI `/api/engineering/*` endpoints (`MODEL_NOT_VALIDATED` remains unchanged), and SQLite databases. Validation confirms **technical compliance only** — never institutional approval, real data availability, or ML model readiness.

---

## 1. Quick Usage

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path("backend").resolve()))

from src.data.engineering_college import (
    compute_canonical_config_checksum,
    validate_assignment_ranges_non_overlapping,
    validate_config_file,
    validate_institution_config,
    validate_typed_json_payload,
)

# Validate a JSON file (draft or active) without modifying it
result = validate_config_file(Path("config/engineering_institution_config.example.json"))
print(result.is_valid, result.config_mode, len(result.errors), len(result.warnings))
print(result.to_dict())

# Compute canonical lowercase SHA-256 (excludes schema_meta.config_checksum_sha256)
checksum = compute_canonical_config_checksum(config_dict)

# Gate downstream code so draft or invalid configs can never be used as active
result.require_valid_active()  # raises ValueError if mode != 'active' or not is_valid
```

---

## 2. Two-Layer Validation Architecture

1. **Structural Validation (`Draft202012Validator` + `FormatChecker()`):**
   - `FormatChecker()` is **always enabled** so `format: "date"` and `format: "date-time"` are strictly validated.
   - `config_mode: "draft"` permits `null` placeholders on unfinalized institutional rules while catching invalid types, unknown keys/enums, and unsafe constants.
   - `config_mode: "active"` forbids `null` on all mandatory rules, locks `example_only: false`, requires lowercase 64-hex `config_checksum_sha256`, requires `missing_graded_at_policy: "exclude_from_cutoff_snapshot"`, requires `unknown_condonation_feature_policy: "exclude_from_snapshot"`, and allows `max_score: null` on `audit` pass/fail components.
2. **All 16 Cross-Field Invariants:**
   - **`INV-01`–`INV-15`:** Executed on every config dict (`draft` emits `warning` when a required input is missing, `error` on concrete contradictions; `active` emits `error` on missing inputs and contradictions).
   - **`INV-16` (Deferred Row-Level Invariant):** Non-overlapping `student_academic_assignments` term ranges cannot be evaluated on a static regulation JSON file. It is **explicitly reported** in `deferred_invariants` (`INV16_DEFERRED_ENTITY_RUNTIME_CHECK`) and implemented as a standalone ingestion helper: `validate_assignment_ranges_non_overlapping(assignments)`.

---

## 3. Typed Override `$defs` Validation

For future database JSON columns (`subjects.ltp_metadata_json`, `subjects.rule_override_json`, `course_offerings.*_override_json`):

```python
issues = validate_typed_json_payload("ltpMetadata", {"lecture_hours_per_week": 3, "tutorial_hours_per_week": 1, "practical_hours_per_week": 2})
```

Supported definition names: `"ltpMetadata"`, `"subjectRuleOverride"`, `"offeringPolicyOverride"`.

---

## 4. Safety Rules

- Never auto-promote `draft` → `active`.
- Never silently fill missing academic rules or assume Vignan/JNTU defaults.
- Always compute `config_checksum_sha256` from canonical JSON (`sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=False`) **excluding** `schema_meta.config_checksum_sha256`.
- Note on packaging: `jsonschema` (`4.23.0` installed locally) should be added to `backend/requirements.txt` during the next dependency review.

---

## 5. Running Tests

```powershell
python -m pytest tests/data/test_engineering_config_validator.py -v
```

