"""Generate sample Excel files for testing upload validation and faculty dashboard.

All generated files contain SYNTHETIC DEMO data (seed distinct from ML training)
and MUST NOT be mistaken for real institutional student records.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ml_pipeline.dataset_generator import generate_synthetic_college_dataset

SAMPLE_DIR = Path(__file__).resolve().parent


def _write_with_notes(path: Path, df: pd.DataFrame, sheet_name: str, notes: list[str]) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
        notes_df = pd.DataFrame({"Important Notice": notes})
        notes_df.to_excel(writer, sheet_name="Notes", index=False)


def generate_all_samples() -> None:
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Valid 60-student cohort (distinct seed from training seed=42)
    valid_df, _ = generate_synthetic_college_dataset(
        n_samples=60, seed=2026, include_missing=False, id_prefix="DEMO"
    )
    # Drop target columns (faculty does not know final_exam_score yet!)
    input_cols = [
        "student_id",
        "student_name",
        "program",
        "semester",
        "section",
        "attendance_pct",
        "internal_assessment_1",
        "internal_assessment_2",
        "assignment_avg",
        "quiz_avg",
        "lab_score",
        "previous_gpa",
        "study_hours_per_week",
        "lms_logins_per_week",
        "prior_backlogs",
    ]
    valid_df = valid_df[input_cols].copy()
    # Add realistic sparse blanks in optional columns to showcase warning banners
    valid_df.loc[4, "lab_score"] = np.nan
    valid_df.loc[11, "study_hours_per_week"] = np.nan
    valid_df.loc[22, "lms_logins_per_week"] = np.nan

    _write_with_notes(
        SAMPLE_DIR / "demo_students_valid.xlsx",
        valid_df,
        sheet_name="StudentRecords",
        notes=[
            "SYNTHETIC DEMO FILE generated for Phase 1 testing (seed=2026, distinct from training seed=42).",
            "Do NOT interpret predictions from this file as real student outcomes.",
            "3 sparse blanks exist in optional columns (lab_score, study_hours_per_week, lms_logins_per_week) to demonstrate imputation warnings.",
        ],
    )

    # 2. Valid 30-student file using alias/custom column headers
    alias_df, _ = generate_synthetic_college_dataset(
        n_samples=30, seed=777, include_missing=False, id_prefix="HDR"
    )
    alias_df = alias_df[input_cols].rename(
        columns={
            "student_id": "Roll No",
            "student_name": "Full Name",
            "program": "Dept",
            "semester": "Sem",
            "section": "Sec",
            "attendance_pct": "Attendance %",
            "internal_assessment_1": "IA1",
            "internal_assessment_2": "IA2",
            "assignment_avg": "Assignments",
            "quiz_avg": "Quizzes",
            "lab_score": "Practical",
            "previous_gpa": "CGPA",
            "study_hours_per_week": "Study Hours",
            "lms_logins_per_week": "LMS Logins",
            "prior_backlogs": "Backlogs",
        }
    )
    _write_with_notes(
        SAMPLE_DIR / "demo_students_custom_headers.xlsx",
        alias_df,
        sheet_name="CohortA",
        notes=[
            "SYNTHETIC DEMO FILE using common faculty header aliases (Roll No, IA1, CGPA, Attendance %, etc.).",
            "Tests configurable schema alias resolution before prediction.",
        ],
    )

    # 3. File with intentional validation errors covering every validation rule
    err_df, _ = generate_synthetic_college_dataset(
        n_samples=12, seed=999, include_missing=False, id_prefix="ERR"
    )
    err_df = err_df[input_cols].copy().astype({"internal_assessment_1": object})
    err_df.loc[1, "student_id"] = "ERR0001"  # Duplicate student ID
    err_df.loc[2, "student_id"] = None  # Missing student ID
    err_df.loc[3, "attendance_pct"] = 108.5  # Attendance > 100
    err_df.loc[4, "attendance_pct"] = -12.0  # Attendance < 0
    err_df.loc[5, "internal_assessment_1"] = "absent"  # Non-numeric score
    err_df.loc[6, "internal_assessment_2"] = 118.0  # Score > 100
    err_df.loc[7, "quiz_avg"] = -5.0  # Score < 0
    err_df.loc[8, "previous_gpa"] = 12.4  # GPA > 10
    err_df.loc[9, "assignment_avg"] = np.nan  # Missing required feature
    err_df.loc[10, "prior_backlogs"] = 1.5  # Non-integer backlog count
    err_df.loc[11, "lab_score"] = np.nan  # Missing optional feature (warning)

    _write_with_notes(
        SAMPLE_DIR / "demo_students_with_errors.xlsx",
        err_df,
        sheet_name="ErrorTest",
        notes=[
            "INTENTIONAL ERROR FIXTURE for testing pre-processing validation rules.",
            "Includes duplicate ID, missing ID, out-of-range attendance, non-numeric score, out-of-range scores/GPA, non-integer backlog, and missing values.",
        ],
    )
    print(f"Generated sample Excel files in {SAMPLE_DIR}")


if __name__ == "__main__":
    generate_all_samples()

