"""Synthetic mini-OULAD fixture helpers strictly for unit tests (never touches real data)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def write_mini_oulad(raw_dir: Path) -> Path:
    """Create a tiny valid 7-file OULAD fixture covering multi-module students,
    Exams, late/future submissions, future VLE clicks, banked items, GGG zero weight,
    imd_band '10-20', and both exact-duplicate and differing-click VLE rows.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)

    pd.DataFrame(
        [
            {"code_module": "AAA", "code_presentation": "2013J", "module_presentation_length": 200},
            {"code_module": "GGG", "code_presentation": "2014J", "module_presentation_length": 200},
        ]
    ).to_csv(raw_dir / "courses.csv", index=False)

    pd.DataFrame(
        [
            {"code_module": "AAA", "code_presentation": "2013J", "id_assessment": 101, "assessment_type": "TMA", "date": 20, "weight": 40},
            {"code_module": "AAA", "code_presentation": "2013J", "id_assessment": 102, "assessment_type": "TMA", "date": 50, "weight": 60},
            {"code_module": "AAA", "code_presentation": "2013J", "id_assessment": 103, "assessment_type": "Exam", "date": 190, "weight": 100},
            {"code_module": "GGG", "code_presentation": "2014J", "id_assessment": 201, "assessment_type": "CMA", "date": 25, "weight": 0},
            {"code_module": "GGG", "code_presentation": "2014J", "id_assessment": 202, "assessment_type": "Exam", "date": 195, "weight": 100},
        ]
    ).to_csv(raw_dir / "assessments.csv", index=False)

    pd.DataFrame(
        [
            {"id_site": 1, "code_module": "AAA", "code_presentation": "2013J", "activity_type": "resource", "week_from": "?", "week_to": "?"},
            {"id_site": 2, "code_module": "AAA", "code_presentation": "2013J", "activity_type": "forumng", "week_from": 1, "week_to": 4},
            {"id_site": 3, "code_module": "GGG", "code_presentation": "2014J", "activity_type": "quiz", "week_from": "?", "week_to": "?"},
        ]
    ).to_csv(raw_dir / "vle.csv", index=False)

    # Note: id_student=10 is enrolled in BOTH AAA/2013J AND GGG/2014J!
    pd.DataFrame(
        [
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 10, "gender": "M", "region": "Scotland", "highest_education": "HE Qualification", "imd_band": "10-20", "age_band": "0-35", "num_of_prev_attempts": 0, "studied_credits": 60, "disability": "N", "final_result": "Pass"},
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 11, "gender": "F", "region": "Wales", "highest_education": "A Level or Equivalent", "imd_band": "?", "age_band": "35-55", "num_of_prev_attempts": 1, "studied_credits": 120, "disability": "Y", "final_result": "Withdrawn"},
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 12, "gender": "M", "region": "London Region", "highest_education": "HE Qualification", "imd_band": "80-90%", "age_band": "0-35", "num_of_prev_attempts": 0, "studied_credits": 60, "disability": "N", "final_result": "Distinction"},
            {"code_module": "GGG", "code_presentation": "2014J", "id_student": 10, "gender": "M", "region": "Scotland", "highest_education": "HE Qualification", "imd_band": "20-30%", "age_band": "0-35", "num_of_prev_attempts": 0, "studied_credits": 60, "disability": "N", "final_result": "Fail"},
            {"code_module": "GGG", "code_presentation": "2014J", "id_student": 13, "gender": "F", "region": "North Region", "highest_education": "Lower Than A Level", "imd_band": "50-60%", "age_band": "0-35", "num_of_prev_attempts": 0, "studied_credits": 60, "disability": "N", "final_result": "Pass"},
        ]
    ).to_csv(raw_dir / "studentInfo.csv", index=False)

    pd.DataFrame(
        [
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 10, "date_registration": -30, "date_unregistration": "?"},
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 11, "date_registration": -10, "date_unregistration": 25},
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 12, "date_registration": 45, "date_unregistration": "?"},  # registered after day 28!
            {"code_module": "GGG", "code_presentation": "2014J", "id_student": 10, "date_registration": -15, "date_unregistration": "?"},
            {"code_module": "GGG", "code_presentation": "2014J", "id_student": 13, "date_registration": -5, "date_unregistration": "?"},
        ]
    ).to_csv(raw_dir / "studentRegistration.csv", index=False)

    pd.DataFrame(
        [
            # Student 10 in AAA: day 18 TMA=80, day 55 TMA=90 (future for day 28!), Exam day 10=99 (MUST be excluded!)
            {"id_assessment": 101, "id_student": 10, "date_submitted": 18, "is_banked": 0, "score": 80},
            {"id_assessment": 102, "id_student": 10, "date_submitted": 55, "is_banked": 0, "score": 90},
            {"id_assessment": 103, "id_student": 10, "date_submitted": 10, "is_banked": 0, "score": 99},
            # Student 10 in GGG: day 22 CMA=40 (weight 0 -> weighted_score NaN, mean=40!)
            {"id_assessment": 201, "id_student": 10, "date_submitted": 22, "is_banked": 0, "score": 40},
            # Student 12 in AAA: banked score on day -1
            {"id_assessment": 101, "id_student": 12, "date_submitted": -1, "is_banked": 1, "score": 95},
            # Student 11 in AAA: submitted with missing score '?'
            {"id_assessment": 101, "id_student": 11, "date_submitted": 21, "is_banked": 0, "score": "?"},
        ]
    ).to_csv(raw_dir / "studentAssessment.csv", index=False)

    pd.DataFrame(
        [
            # Exact duplicate row (sum_click=1 twice) AND same-key different-click (sum_click=4) for student 10 day -2
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 10, "id_site": 1, "date": -2, "sum_click": 4},
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 10, "id_site": 1, "date": -2, "sum_click": 1},
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 10, "id_site": 1, "date": -2, "sum_click": 1},
            # In-course day 20 activity (<=28) and day 45 (>28, <=60)
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 10, "id_site": 2, "date": 20, "sum_click": 5},
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 10, "id_site": 2, "date": 45, "sum_click": 12},
            # Student 10 in GGG (separate enrollment!)
            {"code_module": "GGG", "code_presentation": "2014J", "id_student": 10, "id_site": 3, "date": 10, "sum_click": 3},
            # Student 12 day 100 (only visible at >=120)
            {"code_module": "AAA", "code_presentation": "2013J", "id_student": 12, "id_site": 1, "date": 100, "sum_click": 7},
        ]
    ).to_csv(raw_dir / "studentVle.csv", index=False)
    return raw_dir

