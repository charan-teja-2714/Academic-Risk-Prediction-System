"""SQLite database initialization and connection helpers."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import DB_PATH

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_configs (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    schema_version TEXT NOT NULL,
    schema_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS uploads (
    upload_id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    sheet_name TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    row_count INTEGER NOT NULL DEFAULT 0,
    column_mapping_json TEXT NOT NULL,
    column_overrides_json TEXT NOT NULL DEFAULT '{}',
    validation_report_json TEXT NOT NULL,
    schema_snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prediction_batches (
    batch_id TEXT PRIMARY KEY,
    upload_id TEXT,
    label TEXT NOT NULL,
    filename TEXT NOT NULL,
    model_version TEXT NOT NULL,
    classifier_algorithm TEXT NOT NULL,
    regressor_algorithm TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 0,
    academic_level TEXT NOT NULL,
    dataset_source_label TEXT NOT NULL,
    disclaimer TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    student_count INTEGER NOT NULL,
    high_risk_count INTEGER NOT NULL,
    moderate_risk_count INTEGER NOT NULL,
    low_risk_count INTEGER NOT NULL,
    avg_predicted_score REAL NOT NULL,
    avg_attendance_pct REAL,
    imputed_cell_count INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (upload_id) REFERENCES uploads(upload_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS student_predictions (
    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    student_id TEXT NOT NULL,
    student_name TEXT NOT NULL,
    program TEXT,
    semester TEXT,
    section TEXT,
    attendance_pct REAL,
    internal_assessment_1 REAL,
    internal_assessment_2 REAL,
    assignment_avg REAL,
    quiz_avg REAL,
    lab_score REAL,
    previous_gpa REAL,
    study_hours_per_week REAL,
    lms_logins_per_week REAL,
    prior_backlogs REAL,
    raw_features_json TEXT NOT NULL,
    normalized_features_json TEXT NOT NULL,
    imputed_fields_json TEXT NOT NULL,
    predicted_final_score REAL NOT NULL,
    predicted_risk_category TEXT NOT NULL,
    prob_low REAL NOT NULL,
    prob_moderate REAL NOT NULL,
    prob_high REAL NOT NULL,
    elevated_risk_prob REAL NOT NULL,
    top_risk_driver TEXT,
    top_protective_driver TEXT,
    shap_explanation_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (batch_id) REFERENCES prediction_batches(batch_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_student_predictions_batch ON student_predictions(batch_id);
CREATE INDEX IF NOT EXISTS idx_student_predictions_risk ON student_predictions(batch_id, predicted_risk_category);
CREATE INDEX IF NOT EXISTS idx_student_predictions_student ON student_predictions(batch_id, student_id);

CREATE TABLE IF NOT EXISTS oulad_batches (
    batch_id TEXT PRIMARY KEY,
    batch_type TEXT NOT NULL,
    filename TEXT,
    checkpoint_day INTEGER NOT NULL,
    total_rows INTEGER NOT NULL,
    valid_rows_count INTEGER NOT NULL,
    invalid_rows_count INTEGER NOT NULL,
    at_risk_count INTEGER NOT NULL,
    not_at_risk_count INTEGER NOT NULL,
    outcome_distribution_json TEXT NOT NULL,
    warnings_json TEXT NOT NULL,
    errors_json TEXT NOT NULL,
    upload_timestamp TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS oulad_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    excel_row INTEGER,
    student_reference TEXT NOT NULL,
    checkpoint_day INTEGER NOT NULL,
    risk_status TEXT NOT NULL,
    risk_score REAL NOT NULL,
    predicted_outcome TEXT NOT NULL,
    class_scores_json TEXT NOT NULL,
    data_completeness TEXT NOT NULL,
    imputed_features_count INTEGER NOT NULL,
    warnings_json TEXT NOT NULL,
    original_inputs_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (batch_id) REFERENCES oulad_batches(batch_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_oulad_results_batch ON oulad_results(batch_id);
"""


def init_db(db_path: Path | None = None) -> None:
    target = Path(db_path) if db_path else DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(target)) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.executescript(SCHEMA_SQL)
        conn.commit()


@contextmanager
def get_conn(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    target = Path(db_path) if db_path else DB_PATH
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

