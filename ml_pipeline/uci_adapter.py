"""Adapter for loading the real public UCI Student Performance dataset.

ACADEMIC INTEGRITY NOTICE:
The UCI Student Performance dataset (Cortez & Silva, 2008) contains SECONDARY
SCHOOL (Portuguese high-school) student records — NOT university/college data.
Any model trained via this adapter is explicitly tagged:
    academic_level = "secondary_school"
and MUST NOT be presented as validated college-level predictive accuracy.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ml_pipeline.schema import derive_risk_category


def load_uci_student_performance(
    csv_path: Path | str,
    high_risk_lt: float = 50.0,
    moderate_risk_lt: float = 65.0,
    max_absences_ref: float = 93.0,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Map UCI student-mat.csv / student-por.csv (0-20 scale) into the shared schema.

    Columns G1, G2, and G3 are on a 0-20 scale in UCI; G3 is mapped strictly to
    final_exam_score (0-100) and excluded from predictor features.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"UCI CSV not found: {path}")

    raw = pd.read_csv(path, sep=";")
    required_uci = {"G1", "G2", "G3", "absences", "studytime", "failures"}
    missing = required_uci - set(raw.columns)
    if missing:
        raise ValueError(f"File does not appear to be UCI Student Performance format; missing {sorted(missing)}")

    # Map studytime category (1..4) to midpoint weekly hours estimate
    study_map = {1: 1.5, 2: 3.5, 3: 7.5, 4: 12.0}

    df = pd.DataFrame(
        {
            "student_id": [f"UCI{i + 1:04d}" for i in range(len(raw))],
            "student_name": [f"UCI Record {i + 1}" for i in range(len(raw))],
            "program": "Secondary School",
            "semester": "Annual",
            "section": raw["school"] if "school" in raw.columns else "N/A",
            "attendance_pct": np.clip(100.0 * (1.0 - raw["absences"].astype(float) / max_absences_ref), 0.0, 100.0),
            "internal_assessment_1": np.clip(raw["G1"].astype(float) * 5.0, 0.0, 100.0),
            "internal_assessment_2": np.clip(raw["G2"].astype(float) * 5.0, 0.0, 100.0),
            # UCI lacks distinct assignment/quiz/lab/GPA/LMS fields; keep NaN so
            # pipeline median imputation handles them honestly without fabricating values.
            "assignment_avg": np.nan,
            "quiz_avg": np.nan,
            "lab_score": np.nan,
            "previous_gpa": np.nan,
            "study_hours_per_week": raw["studytime"].map(study_map).astype(float),
            "lms_logins_per_week": np.nan,
            "prior_backlogs": raw["failures"].astype(float),
            "final_exam_score": np.clip(raw["G3"].astype(float) * 5.0, 0.0, 100.0),
        }
    )

    df["risk_category"] = [
        derive_risk_category(score, high_risk_lt=high_risk_lt, moderate_risk_lt=moderate_risk_lt)
        for score in df["final_exam_score"]
    ]

    metadata = {
        "dataset_id": f"uci_student_performance_{path.stem}",
        "dataset_label": f"UCI Student Performance ({path.name}) — Secondary School",
        "source": str(path.name),
        "citation": "Cortez, P. & Silva, A. (2008). Using Data Mining to Predict Secondary School Student Performance.",
        "academic_level": "secondary_school",
        "is_demo": False,
        "disclaimer": (
            "SECONDARY SCHOOL DATASET: Trained on the public UCI Student Performance dataset "
            "(Portuguese secondary education). Do NOT claim college-level predictive accuracy "
            "or deploy directly on university cohorts without institutional retraining."
        ),
        "n_samples": int(len(df)),
        "class_distribution": {
            str(k): int(v) for k, v in df["risk_category"].value_counts().sort_index().items()
        },
        "target_score_summary": {
            "mean": round(float(df["final_exam_score"].mean()), 2),
            "std": round(float(df["final_exam_score"].std()), 2),
            "min": round(float(df["final_exam_score"].min()), 2),
            "max": round(float(df["final_exam_score"].max()), 2),
        },
    }
    return df, metadata

