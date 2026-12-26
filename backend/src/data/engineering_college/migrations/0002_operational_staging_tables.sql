-- Migration 0002: Operational Ingestion Staging Tables
-- Server-side staging begins ONLY after a batch is submitted to the backend.
-- Client-only DRAFT_UNSUBMITTED is intentionally excluded from lifecycle_status CHECK.
-- Ephemeral operational tables — never replacements for the 20 canonical MVP tables.

CREATE TABLE ingestion_staging_batches (
    institution_id               TEXT    NOT NULL,
    staging_batch_id             TEXT    NOT NULL,
    source_type                  TEXT    NOT NULL CHECK (source_type IN ('EXCEL_UPLOAD', 'MANUAL_ENTRY', 'AI_ASSISTED')),
    template_type                TEXT,
    template_version             TEXT,
    original_filename_sanitized  TEXT,
    file_sha256                  TEXT    CHECK (
        file_sha256 IS NULL
        OR (length(file_sha256) = 64 AND file_sha256 NOT GLOB '*[^a-f0-9]*')
    ),
    regulation_id                TEXT,
    config_checksum_sha256       TEXT    CHECK (
        config_checksum_sha256 IS NULL
        OR (length(config_checksum_sha256) = 64 AND config_checksum_sha256 NOT GLOB '*[^a-f0-9]*')
    ),
    submitted_by_faculty_id      TEXT    NOT NULL CHECK (length(submitted_by_faculty_id) >= 1),
    authorized_department_code   TEXT,
    authorized_offering_id       TEXT,
    approved_by_faculty_id       TEXT,
    approved_at                  TEXT,
    idempotency_key              TEXT,
    validation_status            TEXT    NOT NULL CHECK (
        validation_status IN ('PENDING', 'PASSED', 'PASSED_WITH_WARNINGS', 'FAILED')
    ),
    lifecycle_status             TEXT    NOT NULL CHECK (
        lifecycle_status IN (
            'RECEIVED', 'PARSING', 'PARSE_FAILED', 'VALIDATING', 'VALIDATION_FAILED',
            'STAGED_READY', 'APPROVED', 'COMMITTING', 'COMMITTED', 'COMMIT_FAILED',
            'SUPERSEDED', 'CANCELLED', 'EXPIRED'
        )
    ),
    row_count                    INTEGER NOT NULL DEFAULT 0 CHECK (row_count >= 0),
    valid_row_count              INTEGER NOT NULL DEFAULT 0 CHECK (valid_row_count >= 0),
    blocking_error_count         INTEGER NOT NULL DEFAULT 0 CHECK (blocking_error_count >= 0),
    warning_count                INTEGER NOT NULL DEFAULT 0 CHECK (warning_count >= 0),
    validation_summary_json      TEXT    NOT NULL DEFAULT '{}',
    committed_ingestion_batch_id TEXT,
    superseded_by_batch_id       TEXT,
    created_at                   TEXT    NOT NULL,
    updated_at                   TEXT    NOT NULL,
    expires_at                   TEXT    NOT NULL,
    PRIMARY KEY (institution_id, staging_batch_id),
    FOREIGN KEY (institution_id) REFERENCES institutions (institution_id),
    FOREIGN KEY (institution_id, regulation_id)
        REFERENCES academic_regulations (institution_id, regulation_id),
    FOREIGN KEY (institution_id, committed_ingestion_batch_id)
        REFERENCES data_ingestion_batches (institution_id, ingestion_batch_id),
    FOREIGN KEY (institution_id, superseded_by_batch_id)
        REFERENCES ingestion_staging_batches (institution_id, staging_batch_id)
);

CREATE UNIQUE INDEX uq_staging_batches_idempotency
    ON ingestion_staging_batches (institution_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE INDEX idx_staging_batches_lifecycle_expiry
    ON ingestion_staging_batches (institution_id, lifecycle_status, expires_at);

CREATE INDEX idx_staging_batches_faculty
    ON ingestion_staging_batches (institution_id, submitted_by_faculty_id, created_at);

CREATE INDEX idx_staging_batches_file_sha256
    ON ingestion_staging_batches (institution_id, file_sha256)
    WHERE file_sha256 IS NOT NULL;

CREATE TABLE ingestion_staging_rows (
    institution_id          TEXT    NOT NULL,
    staging_row_id          TEXT    NOT NULL,
    staging_batch_id        TEXT    NOT NULL,
    target_entity           TEXT    NOT NULL CHECK (length(target_entity) >= 1),
    sheet_name              TEXT,
    source_row_number       INTEGER CHECK (source_row_number IS NULL OR source_row_number >= 1),
    anonymous_student_id    TEXT    CHECK (anonymous_student_id IS NULL OR length(anonymous_student_id) BETWEEN 4 AND 64),
    natural_key_hint        TEXT,
    raw_payload_json        TEXT    NOT NULL,
    normalized_payload_json TEXT,
    record_state            TEXT    NOT NULL CHECK (
        record_state IN ('PARSED', 'STRUCTURALLY_VALID', 'ACADEMICALLY_VALID', 'INVALID', 'SKIPPED_IDENTICAL')
    ),
    validation_status       TEXT    NOT NULL CHECK (
        validation_status IN ('PENDING', 'VALID', 'WARNING', 'ERROR')
    ),
    blocking_error_count    INTEGER NOT NULL DEFAULT 0 CHECK (blocking_error_count >= 0),
    warning_count           INTEGER NOT NULL DEFAULT 0 CHECK (warning_count >= 0),
    issues_json             TEXT    NOT NULL DEFAULT '[]',
    created_at              TEXT    NOT NULL,
    PRIMARY KEY (institution_id, staging_row_id),
    FOREIGN KEY (institution_id, staging_batch_id)
        REFERENCES ingestion_staging_batches (institution_id, staging_batch_id)
        ON DELETE CASCADE
);

CREATE INDEX idx_staging_rows_batch_status
    ON ingestion_staging_rows (institution_id, staging_batch_id, validation_status);

CREATE INDEX idx_staging_rows_batch_entity
    ON ingestion_staging_rows (institution_id, staging_batch_id, target_entity, source_row_number);

