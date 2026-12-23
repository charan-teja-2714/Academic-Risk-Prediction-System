"""Reproducible synthetic college-style demonstration dataset generator.

IMPORTANT ACADEMIC INTEGRITY NOTICE:
This module generates a SYNTHETIC dataset purely for testing the ML pipeline,
SHAP integration, Excel validation workflow, and faculty dashboard UI.
It does NOT represent real institutional student records and MUST NOT be used
to make real high-stakes academic decisions or claim real-world accuracy.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ml_pipeline.schema import derive_risk_category

DATASET_ID = "synthetic_college_demo_v1"
DATASET_LABEL = "Synthetic College Academic Demo Dataset (v1)"
ACADEMIC_LEVEL = "college_synthetic_demo"
DISCLAIMER = (
    "DEMO / SYNTHETIC DATA: Trained on synthetically generated college-style records "
    "(synthetic_college_demo_v1). Results validate pipeline functionality and UI display only "
    "— NOT validated on real institutional student outcomes."
)

PROGRAMS = ["B.Tech CS", "B.Tech IT", "B.Tech ECE", "BCA", "B.Sc Data Science"]
SEMESTERS = ["Sem 2", "Sem 3", "Sem 4", "Sem 5", "Sem 6"]
SECTIONS = ["A", "B", "C"]

FIRST_NAMES = [
    "Aarav", "Aditi", "Akash", "Ananya", "Arjun", "Bhavna", "Chaitanya", "Deepak",
    "Divya", "Esha", "Farhan", "Gauri", "Harsh", "Ishita", "Jayesh", "Kavya",
    "Kiran", "Lakshmi", "Manish", "Meera", "Nikhil", "Nisha", "Omkar", "Pallavi",
    "Pranav", "Priya", "Rahul", "Riya", "Rohan", "Sakshi", "Sanjay", "Shreya",
    "Siddharth", "Sneha", "Tanvi", "Uday", "Varun", "Vidya", "Vikram", "Zoya",
]
LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Nair", "Reddy", "Kulkarni", "Iyer", "Desai",
    "Joshi", "Gupta", "Mehta", "Rao", "Singh", "Menon", "Bhat", "Chauhan",
    "Kapoor", "Mishra", "Pillai", "Thakur", "Banerjee", "Das", "Khan", "Malhotra",
]


def generate_synthetic_college_dataset(
    n_samples: int = 2000,
    seed: int = 42,
    include_missing: bool = True,
    high_risk_lt: float = 50.0,
    moderate_risk_lt: float = 65.0,
    id_prefix: str = "SYN",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Generate a realistic, non-linear synthetic college student dataset.

    Returns (dataframe, provenance_metadata).
    """
    rng = np.random.default_rng(seed)

    # Latent academic profile (unobserved in real data) drives correlated metrics
    ability = rng.normal(0.0, 1.0, size=n_samples)
    consistency = np.clip(0.55 * ability + rng.normal(0.0, 0.85, size=n_samples), -2.8, 2.8)
    disruption = rng.binomial(1, 0.14, size=n_samples)  # e.g., health/work disruption

    # Prior GPA (0-10 scale)
    previous_gpa = np.clip(6.85 + 1.15 * ability + 0.35 * consistency + rng.normal(0, 0.65, n_samples), 2.5, 9.95)

    # Attendance (%) — nonlinear lower tail for disrupted/low-consistency students
    attendance_pct = np.clip(
        76.0 + 9.5 * consistency + 3.0 * ability - 16.0 * disruption + rng.normal(0, 8.5, n_samples),
        22.0,
        100.0,
    )

    # Prior backlogs (count 0-8) — Poisson driven by low ability/consistency
    backlog_rate = np.clip(np.exp(-0.55 - 0.85 * ability - 0.45 * consistency + 0.7 * disruption), 0.05, 4.5)
    prior_backlogs = np.clip(rng.poisson(backlog_rate), 0, 8).astype(int)

    # Study hours & LMS logins
    study_hours_per_week = np.clip(
        13.5 + 4.8 * consistency + 1.8 * ability - 3.5 * disruption + rng.normal(0, 3.8, n_samples),
        1.0,
        42.0,
    )
    lms_logins_per_week = np.clip(
        14.0 + 5.5 * consistency + 0.35 * study_hours_per_week - 4.0 * disruption + rng.normal(0, 4.2, n_samples),
        0.0,
        48.0,
    )

    # Continuous internal scores (0-100)
    internal_assessment_1 = np.clip(
        62.0 + 11.5 * ability + 4.5 * consistency + 0.18 * (attendance_pct - 75.0)
        - 2.2 * prior_backlogs - 4.5 * disruption + rng.normal(0, 8.5, n_samples),
        10.0,
        100.0,
    )
    # IA2 slightly shifts with engagement & study habits
    internal_assessment_2 = np.clip(
        63.0 + 10.5 * ability + 5.8 * consistency + 0.22 * (attendance_pct - 75.0)
        + 0.45 * (study_hours_per_week - 12.0) - 2.6 * prior_backlogs
        - 6.0 * disruption + rng.normal(0, 8.8, n_samples),
        8.0,
        100.0,
    )
    assignment_avg = np.clip(
        68.0 + 7.5 * ability + 8.5 * consistency + 0.15 * (attendance_pct - 75.0)
        - 5.0 * disruption + rng.normal(0, 8.0, n_samples),
        15.0,
        100.0,
    )
    quiz_avg = np.clip(
        61.0 + 10.0 * ability + 6.0 * consistency + 0.35 * (lms_logins_per_week - 12.0)
        - 2.0 * prior_backlogs + rng.normal(0, 9.0, n_samples),
        10.0,
        100.0,
    )
    lab_score = np.clip(
        69.0 + 8.0 * ability + 7.0 * consistency + 0.16 * (attendance_pct - 75.0)
        - 3.5 * disruption + rng.normal(0, 8.2, n_samples),
        18.0,
        100.0,
    )

    # Nonlinear final exam score with realistic exam-day variance (heteroscedastic noise)
    attendance_penalty = np.where(attendance_pct < 65.0, (65.0 - attendance_pct) * 0.28, 0.0)
    attendance_bonus = np.where(attendance_pct >= 85.0, (attendance_pct - 85.0) * 0.14, 0.0)
    backlog_penalty = 2.8 * np.minimum(prior_backlogs, 5) + np.where(prior_backlogs >= 3, 3.0, 0.0)
    study_effect = 4.2 * np.log1p(study_hours_per_week / 4.0)

    latent_exam = (
        0.25 * internal_assessment_1
        + 0.30 * internal_assessment_2
        + 0.11 * assignment_avg
        + 0.12 * quiz_avg
        + 0.07 * lab_score
        + 2.4 * (previous_gpa - 6.5)
        + 0.12 * (attendance_pct - 75.0)
        + attendance_bonus
        - attendance_penalty
        + 0.18 * (lms_logins_per_week - 12.0)
        + study_effect
        - backlog_penalty
        - 2.5 * disruption
        + 5.2
    )
    noise_std = 5.4 + 1.8 * disruption + np.where(internal_assessment_2 < 45, 1.5, 0.0)
    final_exam_score = np.clip(latent_exam + rng.normal(0.0, noise_std, n_samples), 8.0, 100.0)

    # Construct metadata columns
    student_ids = [f"{id_prefix}{i + 1:04d}" for i in range(n_samples)]
    names = [
        f"{FIRST_NAMES[int(rng.integers(0, len(FIRST_NAMES)))]} {LAST_NAMES[int(rng.integers(0, len(LAST_NAMES)))]}"
        for _ in range(n_samples)
    ]
    programs = rng.choice(PROGRAMS, size=n_samples)
    semesters = rng.choice(SEMESTERS, size=n_samples)
    sections = rng.choice(SECTIONS, size=n_samples)

    df = pd.DataFrame(
        {
            "student_id": student_ids,
            "student_name": names,
            "program": programs,
            "semester": semesters,
            "section": sections,
            "attendance_pct": np.round(attendance_pct, 1),
            "internal_assessment_1": np.round(internal_assessment_1, 1),
            "internal_assessment_2": np.round(internal_assessment_2, 1),
            "assignment_avg": np.round(assignment_avg, 1),
            "quiz_avg": np.round(quiz_avg, 1),
            "lab_score": np.round(lab_score, 1),
            "previous_gpa": np.round(previous_gpa, 2),
            "study_hours_per_week": np.round(study_hours_per_week, 1),
            "lms_logins_per_week": np.round(lms_logins_per_week, 1),
            "prior_backlogs": prior_backlogs.astype(float),
            "final_exam_score": np.round(final_exam_score, 1),
        }
    )

    df["risk_category"] = [
        derive_risk_category(score, high_risk_lt=high_risk_lt, moderate_risk_lt=moderate_risk_lt)
        for score in df["final_exam_score"]
    ]

    # Optionally introduce small realistic missingness in optional features so
    # median imputation inside the ML Pipeline is verified end-to-end.
    if include_missing:
        for col, frac in [
            ("lab_score", 0.04),
            ("study_hours_per_week", 0.05),
            ("lms_logins_per_week", 0.04),
            ("prior_backlogs", 0.02),
            ("quiz_avg", 0.01),
        ]:
            mask = rng.random(n_samples) < frac
            df.loc[mask, col] = np.nan

    metadata = {
        "dataset_id": DATASET_ID,
        "dataset_label": DATASET_LABEL,
        "source": "Generated deterministically by ml_pipeline/dataset_generator.py",
        "academic_level": ACADEMIC_LEVEL,
        "is_demo": True,
        "disclaimer": DISCLAIMER,
        "n_samples": int(n_samples),
        "seed": int(seed),
        "include_missing": include_missing,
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


def save_generated_dataset(output_path: Path, n_samples: int = 2000, seed: int = 42) -> Path:
    """Persist a generated CSV dataset to disk for reproducible inspection."""
    df, _ = generate_synthetic_college_dataset(n_samples=n_samples, seed=seed)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    return output_path

