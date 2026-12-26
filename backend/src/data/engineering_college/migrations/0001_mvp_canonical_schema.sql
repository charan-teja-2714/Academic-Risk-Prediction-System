-- Migration 0001: Engineering College MVP Canonical Schema (v0.3.0-draft)
-- Implements the 20 definitive MVP canonical entities ONLY.
-- The 6 deferred entities (#21-#26) are intentionally NOT created here.
-- Zero hardcoded institution-specific academic rules (no Vignan/JNTU defaults).
-- Strict multi-tenant isolation: every child table carries institution_id in PK & FKs.
-- SQLite type mapping: BOOLEAN -> INTEGER CHECK (col IN (0,1)); DATE/TIMESTAMPTZ/JSONB -> TEXT.

-- =============================================================================
-- Layer 0: Root Tenant
-- =============================================================================

CREATE TABLE institutions (
    institution_id      TEXT    PRIMARY KEY,
    institution_code    TEXT    NOT NULL UNIQUE,
    display_name        TEXT    NOT NULL CHECK (length(display_name) BETWEEN 2 AND 160),
    country_code        TEXT    NOT NULL CHECK (length(country_code) = 2 AND country_code NOT GLOB '*[^A-Z]*'),
    timezone            TEXT    NOT NULL CHECK (length(timezone) >= 1),
    status              TEXT    NOT NULL CHECK (status IN ('active', 'suspended', 'archived')),
    data_retention_days INTEGER NOT NULL CHECK (data_retention_days >= 1),
    created_at          TEXT    NOT NULL
);

-- =============================================================================
-- Layer 1: Org / Time / Pseudonymous Student / Batch Provenance
-- =============================================================================

CREATE TABLE academic_regulations (
    institution_id                TEXT    NOT NULL,
    regulation_id                 TEXT    NOT NULL,
    regulation_code               TEXT    NOT NULL CHECK (length(regulation_code) BETWEEN 2 AND 32),
    version                       TEXT    NOT NULL CHECK (length(version) BETWEEN 1 AND 24),
    effective_from_admission_year INTEGER CHECK (effective_from_admission_year IS NULL OR effective_from_admission_year BETWEEN 1990 AND 2100),
    effective_to_admission_year   INTEGER CHECK (
        effective_to_admission_year IS NULL
        OR (
            effective_to_admission_year BETWEEN 1990 AND 2100
            AND (effective_from_admission_year IS NULL OR effective_to_admission_year >= effective_from_admission_year)
        )
    ),
    effective_from_date           TEXT,
    config_mode                   TEXT    NOT NULL CHECK (config_mode IN ('draft', 'active')),
    config_json                   TEXT    NOT NULL,
    config_checksum_sha256        TEXT    CHECK (
        config_checksum_sha256 IS NULL
        OR (length(config_checksum_sha256) = 64 AND config_checksum_sha256 NOT GLOB '*[^a-f0-9]*')
    ),
    approved_by_role              TEXT,
    approved_at                   TEXT,
    is_active                     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    CHECK (
        config_mode != 'active'
        OR (
            effective_from_admission_year IS NOT NULL
            AND effective_from_date IS NOT NULL
            AND config_checksum_sha256 IS NOT NULL
            AND approved_by_role IS NOT NULL
            AND length(approved_by_role) >= 1
            AND approved_at IS NOT NULL
        )
    ),
    PRIMARY KEY (institution_id, regulation_id),
    UNIQUE (institution_id, regulation_code, version),
    FOREIGN KEY (institution_id) REFERENCES institutions (institution_id)
);

CREATE TABLE programmes (
    institution_id    TEXT    NOT NULL,
    programme_id      TEXT    NOT NULL,
    programme_code    TEXT    NOT NULL CHECK (length(programme_code) BETWEEN 2 AND 24),
    programme_name    TEXT    NOT NULL CHECK (length(programme_name) >= 1),
    degree_level      TEXT    NOT NULL CHECK (degree_level IN ('ug', 'pg', 'diploma', 'phd', 'other')),
    nominal_semesters INTEGER NOT NULL CHECK (nominal_semesters >= 1),
    is_active         INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    PRIMARY KEY (institution_id, programme_id),
    UNIQUE (institution_id, programme_code),
    FOREIGN KEY (institution_id) REFERENCES institutions (institution_id)
);

CREATE TABLE departments (
    institution_id  TEXT    NOT NULL,
    department_id   TEXT    NOT NULL,
    department_code TEXT    NOT NULL CHECK (length(department_code) BETWEEN 2 AND 24),
    department_name TEXT    NOT NULL CHECK (length(department_name) >= 1),
    faculty_group   TEXT,
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    PRIMARY KEY (institution_id, department_id),
    UNIQUE (institution_id, department_code),
    FOREIGN KEY (institution_id) REFERENCES institutions (institution_id)
);

CREATE TABLE academic_years (
    institution_id   TEXT    NOT NULL,
    academic_year_id TEXT    NOT NULL,
    year_label       TEXT    NOT NULL CHECK (length(year_label) BETWEEN 1 AND 24),
    start_date       TEXT    NOT NULL,
    end_date         TEXT    NOT NULL,
    is_current       INTEGER NOT NULL DEFAULT 0 CHECK (is_current IN (0, 1)),
    CHECK (start_date < end_date),
    PRIMARY KEY (institution_id, academic_year_id),
    UNIQUE (institution_id, year_label),
    FOREIGN KEY (institution_id) REFERENCES institutions (institution_id)
);

CREATE TABLE student_records (
    institution_id          TEXT    NOT NULL,
    student_key             TEXT    NOT NULL,
    anonymous_student_id    TEXT    NOT NULL CHECK (length(anonymous_student_id) BETWEEN 4 AND 64),
    entry_type              TEXT    NOT NULL CHECK (entry_type IN ('regular', 'lateral', 'transfer')),
    starting_semester_index INTEGER NOT NULL DEFAULT 1 CHECK (starting_semester_index >= 1),
    admission_cohort_year   INTEGER NOT NULL CHECK (admission_cohort_year BETWEEN 1990 AND 2100),
    pseudonym_version       TEXT    NOT NULL CHECK (length(pseudonym_version) >= 1),
    is_active               INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at              TEXT    NOT NULL,
    PRIMARY KEY (institution_id, student_key),
    UNIQUE (institution_id, anonymous_student_id),
    FOREIGN KEY (institution_id) REFERENCES institutions (institution_id)
);

CREATE TABLE data_ingestion_batches (
    institution_id              TEXT    NOT NULL,
    ingestion_batch_id          TEXT    NOT NULL,
    template_type               TEXT    NOT NULL CHECK (length(template_type) >= 1),
    template_version            TEXT    NOT NULL CHECK (length(template_version) >= 1),
    source_system               TEXT    NOT NULL CHECK (length(source_system) >= 1),
    original_filename_sanitized TEXT    NOT NULL CHECK (length(original_filename_sanitized) >= 1),
    file_sha256                 TEXT    NOT NULL CHECK (length(file_sha256) = 64 AND file_sha256 NOT GLOB '*[^a-f0-9]*'),
    deidentification_version    TEXT,
    ethics_approval_ref         TEXT,
    row_count                   INTEGER NOT NULL CHECK (row_count >= 0),
    valid_row_count             INTEGER NOT NULL CHECK (valid_row_count >= 0),
    rejected_row_count          INTEGER NOT NULL CHECK (rejected_row_count >= 0),
    validation_report_json      TEXT    NOT NULL,
    ingested_by_role            TEXT    NOT NULL CHECK (length(ingested_by_role) >= 1),
    ingested_at                 TEXT    NOT NULL,
    retention_expires_at        TEXT    NOT NULL,
    CHECK (valid_row_count + rejected_row_count = row_count),
    PRIMARY KEY (institution_id, ingestion_batch_id),
    FOREIGN KEY (institution_id) REFERENCES institutions (institution_id)
);

-- =============================================================================
-- Layer 2: Cohorts / Semesters / Subject Catalog
-- =============================================================================

CREATE TABLE batches (
    institution_id           TEXT    NOT NULL,
    batch_id                 TEXT    NOT NULL,
    programme_id             TEXT    NOT NULL,
    regulation_id            TEXT    NOT NULL,
    batch_code               TEXT    NOT NULL CHECK (length(batch_code) BETWEEN 2 AND 32),
    admission_year           INTEGER NOT NULL CHECK (admission_year BETWEEN 1990 AND 2100),
    expected_graduation_year INTEGER NOT NULL CHECK (expected_graduation_year BETWEEN 1990 AND 2100),
    lateral_entry_supported  INTEGER NOT NULL DEFAULT 0 CHECK (lateral_entry_supported IN (0, 1)),
    CHECK (expected_graduation_year >= admission_year),
    PRIMARY KEY (institution_id, batch_id),
    UNIQUE (institution_id, batch_code),
    FOREIGN KEY (institution_id, programme_id) REFERENCES programmes (institution_id, programme_id),
    FOREIGN KEY (institution_id, regulation_id) REFERENCES academic_regulations (institution_id, regulation_id)
);

CREATE TABLE semesters (
    institution_id         TEXT    NOT NULL,
    semester_id            TEXT    NOT NULL,
    academic_year_id       TEXT    NOT NULL,
    term_number_in_year    INTEGER NOT NULL CHECK (term_number_in_year BETWEEN 1 AND 4),
    term_type              TEXT    NOT NULL CHECK (term_type IN ('odd', 'even', 'summer', 'trimester', 'quarter', 'annual')),
    program_semester_index INTEGER CHECK (program_semester_index IS NULL OR program_semester_index >= 1),
    start_date             TEXT    NOT NULL,
    instruction_end_date   TEXT,
    exam_start_date        TEXT,
    end_date               TEXT    NOT NULL,
    CHECK (start_date < end_date),
    CHECK (instruction_end_date IS NULL OR (start_date <= instruction_end_date AND instruction_end_date <= end_date)),
    CHECK (exam_start_date IS NULL OR (start_date <= exam_start_date AND exam_start_date <= end_date)),
    PRIMARY KEY (institution_id, semester_id),
    UNIQUE (institution_id, academic_year_id, term_number_in_year),
    FOREIGN KEY (institution_id, academic_year_id) REFERENCES academic_years (institution_id, academic_year_id)
);

CREATE TABLE subjects (
    institution_id             TEXT    NOT NULL,
    subject_id                 TEXT    NOT NULL,
    regulation_id              TEXT    NOT NULL,
    department_id              TEXT,
    subject_code               TEXT    NOT NULL CHECK (length(subject_code) BETWEEN 2 AND 32),
    subject_name               TEXT    NOT NULL CHECK (length(subject_name) >= 1),
    curriculum_bucket          TEXT    NOT NULL CHECK (
        curriculum_bucket IN ('core', 'professional_elective', 'open_elective', 'minor', 'honors', 'mandatory_non_credit')
    ),
    credits                    REAL    NOT NULL CHECK (credits >= 0),
    subject_type               TEXT    NOT NULL CHECK (
        subject_type IN ('theory', 'laboratory', 'hybrid', 'project', 'seminar', 'audit', 'elective')
    ),
    is_credit_bearing          INTEGER NOT NULL DEFAULT 1 CHECK (is_credit_bearing IN (0, 1)),
    blocks_promotion_if_failed INTEGER NOT NULL DEFAULT 1 CHECK (blocks_promotion_if_failed IN (0, 1)),
    has_external_exam          INTEGER NOT NULL DEFAULT 1 CHECK (has_external_exam IN (0, 1)),
    ltp_metadata_json          TEXT,
    rule_override_json         TEXT,
    PRIMARY KEY (institution_id, subject_id),
    UNIQUE (institution_id, regulation_id, subject_code),
    FOREIGN KEY (institution_id, regulation_id) REFERENCES academic_regulations (institution_id, regulation_id),
    FOREIGN KEY (institution_id, department_id) REFERENCES departments (institution_id, department_id)
);

-- =============================================================================
-- Layer 3: Course Offerings & Semester Enrollments
-- =============================================================================

CREATE TABLE course_offerings (
    institution_id                  TEXT NOT NULL,
    offering_id                     TEXT NOT NULL,
    subject_id                      TEXT NOT NULL,
    semester_id                     TEXT NOT NULL,
    department_id                   TEXT NOT NULL,
    batch_id                        TEXT,
    ingestion_batch_id              TEXT NOT NULL,
    section_code                    TEXT,
    offering_start_date             TEXT NOT NULL,
    offering_end_date               TEXT NOT NULL,
    internal_weight_pct_override    REAL CHECK (internal_weight_pct_override IS NULL OR (internal_weight_pct_override BETWEEN 0 AND 100)),
    external_weight_pct_override    REAL CHECK (external_weight_pct_override IS NULL OR (external_weight_pct_override BETWEEN 0 AND 100)),
    internal_max_override           REAL CHECK (internal_max_override IS NULL OR internal_max_override >= 0),
    external_max_override           REAL CHECK (external_max_override IS NULL OR external_max_override >= 0),
    attendance_policy_override_json TEXT,
    pass_policy_override_json       TEXT,
    CHECK (offering_start_date <= offering_end_date),
    PRIMARY KEY (institution_id, offering_id),
    UNIQUE (institution_id, semester_id, offering_id),
    FOREIGN KEY (institution_id, subject_id) REFERENCES subjects (institution_id, subject_id),
    FOREIGN KEY (institution_id, semester_id) REFERENCES semesters (institution_id, semester_id),
    FOREIGN KEY (institution_id, department_id) REFERENCES departments (institution_id, department_id),
    FOREIGN KEY (institution_id, batch_id) REFERENCES batches (institution_id, batch_id),
    FOREIGN KEY (institution_id, ingestion_batch_id) REFERENCES data_ingestion_batches (institution_id, ingestion_batch_id)
);

CREATE TABLE semester_enrollments (
    institution_id            TEXT    NOT NULL,
    semester_enrollment_id    TEXT    NOT NULL,
    student_key               TEXT    NOT NULL,
    semester_id               TEXT    NOT NULL,
    programme_id              TEXT    NOT NULL,
    department_id             TEXT    NOT NULL,
    batch_id                  TEXT    NOT NULL,
    regulation_id             TEXT    NOT NULL,
    ingestion_batch_id        TEXT    NOT NULL,
    program_semester_number   INTEGER NOT NULL CHECK (program_semester_number >= 1),
    registered_subject_count  INTEGER NOT NULL CHECK (registered_subject_count >= 1),
    registered_credits        REAL    NOT NULL CHECK (registered_credits >= 0),
    prior_completed_semesters INTEGER NOT NULL CHECK (prior_completed_semesters >= 0),
    gap_semesters_count       INTEGER NOT NULL DEFAULT 0 CHECK (gap_semesters_count >= 0),
    PRIMARY KEY (institution_id, semester_enrollment_id),
    UNIQUE (institution_id, student_key, semester_id),
    FOREIGN KEY (institution_id, student_key) REFERENCES student_records (institution_id, student_key),
    FOREIGN KEY (institution_id, semester_id) REFERENCES semesters (institution_id, semester_id),
    FOREIGN KEY (institution_id, programme_id) REFERENCES programmes (institution_id, programme_id),
    FOREIGN KEY (institution_id, department_id) REFERENCES departments (institution_id, department_id),
    FOREIGN KEY (institution_id, batch_id) REFERENCES batches (institution_id, batch_id),
    FOREIGN KEY (institution_id, regulation_id) REFERENCES academic_regulations (institution_id, regulation_id),
    FOREIGN KEY (institution_id, ingestion_batch_id) REFERENCES data_ingestion_batches (institution_id, ingestion_batch_id)
);

-- =============================================================================
-- Layer 4: Semester Status Events / Subject Enrollments / Assessment Components
-- =============================================================================

CREATE TABLE semester_status_events (
    institution_id         TEXT NOT NULL,
    semester_event_id      TEXT NOT NULL,
    semester_enrollment_id TEXT NOT NULL,
    ingestion_batch_id     TEXT NOT NULL,
    status                 TEXT NOT NULL CHECK (
        status IN ('enrolled', 'active', 'leave_of_absence', 'medical_break', 'withdrawn', 'detained', 'completed')
    ),
    effective_timestamp    TEXT NOT NULL,
    recorded_at            TEXT NOT NULL,
    reason_code            TEXT,
    PRIMARY KEY (institution_id, semester_event_id),
    FOREIGN KEY (institution_id, semester_enrollment_id) REFERENCES semester_enrollments (institution_id, semester_enrollment_id),
    FOREIGN KEY (institution_id, ingestion_batch_id) REFERENCES data_ingestion_batches (institution_id, ingestion_batch_id)
);

CREATE TABLE subject_enrollments (
    institution_id           TEXT    NOT NULL,
    subject_enrollment_id    TEXT    NOT NULL,
    student_key              TEXT    NOT NULL,
    semester_id              TEXT    NOT NULL,
    offering_id              TEXT    NOT NULL,
    applicable_regulation_id TEXT    NOT NULL,
    previous_enrollment_id   TEXT,
    ingestion_batch_id       TEXT    NOT NULL,
    attempt_number           INTEGER NOT NULL CHECK (attempt_number >= 1),
    enrollment_type          TEXT    NOT NULL CHECK (
        enrollment_type IN ('regular', 'backlog', 'repeat', 'improvement', 'audit')
    ),
    enrollment_date          TEXT    NOT NULL,
    PRIMARY KEY (institution_id, subject_enrollment_id),
    UNIQUE (institution_id, student_key, offering_id),
    UNIQUE (institution_id, offering_id, subject_enrollment_id),
    FOREIGN KEY (institution_id, student_key, semester_id)
        REFERENCES semester_enrollments (institution_id, student_key, semester_id),
    FOREIGN KEY (institution_id, semester_id, offering_id)
        REFERENCES course_offerings (institution_id, semester_id, offering_id),
    FOREIGN KEY (institution_id, applicable_regulation_id)
        REFERENCES academic_regulations (institution_id, regulation_id),
    FOREIGN KEY (institution_id, previous_enrollment_id)
        REFERENCES subject_enrollments (institution_id, subject_enrollment_id),
    FOREIGN KEY (institution_id, ingestion_batch_id)
        REFERENCES data_ingestion_batches (institution_id, ingestion_batch_id)
);

CREATE TABLE assessment_components (
    institution_id             TEXT    NOT NULL,
    component_id               TEXT    NOT NULL,
    offering_id                TEXT    NOT NULL,
    component_code             TEXT    NOT NULL CHECK (length(component_code) BETWEEN 1 AND 32),
    component_label            TEXT    NOT NULL CHECK (length(component_label) >= 1),
    category                   TEXT    NOT NULL CHECK (
        category IN (
            'internal_exam', 'assignment', 'quiz', 'lab', 'practical',
            'project', 'viva', 'seminar', 'external_exam', 'other'
        )
    ),
    max_score                  REAL    CHECK (max_score IS NULL OR max_score >= 0),
    weight_within_internal_pct REAL    CHECK (weight_within_internal_pct IS NULL OR (weight_within_internal_pct BETWEEN 0 AND 100)),
    weight_within_total_pct    REAL    CHECK (weight_within_total_pct IS NULL OR (weight_within_total_pct BETWEEN 0 AND 100)),
    is_external_final          INTEGER NOT NULL DEFAULT 0 CHECK (is_external_final IN (0, 1)),
    is_mandatory               INTEGER NOT NULL DEFAULT 1 CHECK (is_mandatory IN (0, 1)),
    min_pass_pct               REAL    CHECK (min_pass_pct IS NULL OR (min_pass_pct BETWEEN 0 AND 100)),
    aggregation_rule           TEXT    NOT NULL CHECK (
        aggregation_rule IN ('sum', 'weighted_mean', 'best_k_of_n', 'drop_lowest', 'none')
    ),
    best_of_group              TEXT,
    best_k                     INTEGER CHECK (best_k IS NULL OR best_k >= 1),
    scaling_target             REAL    CHECK (scaling_target IS NULL OR scaling_target > 0),
    scheduled_date             TEXT    NOT NULL,
    publish_date               TEXT,
    sequence_order             INTEGER NOT NULL CHECK (sequence_order >= 1),
    CHECK (is_external_final = 0 OR weight_within_internal_pct IS NULL OR weight_within_internal_pct = 0),
    CHECK (aggregation_rule != 'best_k_of_n' OR (best_of_group IS NOT NULL AND best_k IS NOT NULL)),
    CHECK (publish_date IS NULL OR scheduled_date <= publish_date),
    PRIMARY KEY (institution_id, component_id),
    UNIQUE (institution_id, offering_id, component_code),
    UNIQUE (institution_id, offering_id, component_id),
    FOREIGN KEY (institution_id, offering_id) REFERENCES course_offerings (institution_id, offering_id)
);

-- =============================================================================
-- Layer 5: Immutable Academic Events & Target-Only Outcomes
-- =============================================================================

CREATE TABLE enrollment_status_events (
    institution_id        TEXT NOT NULL,
    event_id              TEXT NOT NULL,
    subject_enrollment_id TEXT NOT NULL,
    ingestion_batch_id    TEXT NOT NULL,
    status                TEXT NOT NULL CHECK (
        status IN ('enrolled', 'active', 'approved_drop', 'academic_withdrawal', 'detained', 'completed')
    ),
    effective_timestamp   TEXT NOT NULL,
    recorded_at           TEXT NOT NULL,
    reason_code           TEXT,
    PRIMARY KEY (institution_id, event_id),
    FOREIGN KEY (institution_id, subject_enrollment_id)
        REFERENCES subject_enrollments (institution_id, subject_enrollment_id),
    FOREIGN KEY (institution_id, ingestion_batch_id)
        REFERENCES data_ingestion_batches (institution_id, ingestion_batch_id)
);

CREATE TABLE attendance_records (
    institution_id         TEXT    NOT NULL,
    attendance_record_id   TEXT    NOT NULL,
    subject_enrollment_id  TEXT    NOT NULL,
    ingestion_batch_id     TEXT    NOT NULL,
    checkpoint_code        TEXT,
    attendance_scope       TEXT    NOT NULL CHECK (
        attendance_scope IN ('classroom_theory', 'laboratory', 'tutorial', 'combined')
    ),
    period_start_date      TEXT    NOT NULL,
    period_end_date        TEXT    NOT NULL,
    as_of_timestamp        TEXT    NOT NULL,
    recorded_at            TEXT    NOT NULL,
    classes_conducted      INTEGER CHECK (classes_conducted IS NULL OR classes_conducted >= 0),
    classes_attended       INTEGER CHECK (classes_attended IS NULL OR classes_attended >= 0),
    classes_approved_leave INTEGER CHECK (classes_approved_leave IS NULL OR classes_approved_leave >= 0),
    condonation_status     TEXT    NOT NULL CHECK (
        condonation_status IN ('raw_pre_condonation', 'condoned_adjusted', 'unknown')
    ),
    attendance_pct_raw     REAL    CHECK (attendance_pct_raw IS NULL OR (attendance_pct_raw BETWEEN 0 AND 100)),
    data_status            TEXT    NOT NULL CHECK (
        data_status IN ('recorded', 'not_yet_started', 'pending_sync', 'missing_unrecorded', 'exempt')
    ),
    source_system          TEXT    NOT NULL CHECK (length(source_system) >= 1),
    CHECK (period_start_date <= period_end_date),
    CHECK (classes_conducted IS NULL OR classes_attended IS NULL OR classes_attended <= classes_conducted),
    CHECK (
        classes_conducted IS NULL
        OR classes_attended IS NULL
        OR classes_approved_leave IS NULL
        OR classes_approved_leave <= (classes_conducted - classes_attended)
    ),
    PRIMARY KEY (institution_id, attendance_record_id),
    UNIQUE (institution_id, subject_enrollment_id, attendance_scope, as_of_timestamp, condonation_status),
    FOREIGN KEY (institution_id, subject_enrollment_id)
        REFERENCES subject_enrollments (institution_id, subject_enrollment_id),
    FOREIGN KEY (institution_id, ingestion_batch_id)
        REFERENCES data_ingestion_batches (institution_id, ingestion_batch_id)
);

CREATE TABLE assessment_records (
    institution_id        TEXT    NOT NULL,
    assessment_record_id  TEXT    NOT NULL,
    offering_id           TEXT    NOT NULL,
    subject_enrollment_id TEXT    NOT NULL,
    component_id          TEXT    NOT NULL,
    ingestion_batch_id    TEXT    NOT NULL,
    attempt_seq           INTEGER NOT NULL CHECK (attempt_seq >= 1),
    is_initial_attempt    INTEGER NOT NULL CHECK (is_initial_attempt IN (0, 1)),
    is_retake             INTEGER NOT NULL DEFAULT 0 CHECK (is_retake IN (0, 1)),
    retake_timestamp      TEXT,
    raw_score             REAL    CHECK (raw_score IS NULL OR raw_score >= 0),
    max_score_at_entry    REAL    NOT NULL CHECK (max_score_at_entry >= 0),
    normalized_score_pct  REAL    CHECK (normalized_score_pct IS NULL OR (normalized_score_pct BETWEEN 0 AND 100)),
    attempt_status        TEXT    NOT NULL CHECK (
        attempt_status IN ('scored', 'absent', 'exempt', 'pending_grading', 'not_yet_conducted', 'missing_unrecorded')
    ),
    submitted_at          TEXT,
    graded_at             TEXT,
    recorded_at           TEXT    NOT NULL,
    source_system         TEXT    NOT NULL CHECK (length(source_system) >= 1),
    CHECK (is_initial_attempt = 0 OR (attempt_seq = 1 AND is_retake = 0)),
    CHECK (is_retake = 0 OR retake_timestamp IS NOT NULL),
    CHECK (attempt_status = 'scored' OR raw_score IS NULL),
    CHECK (raw_score IS NULL OR raw_score <= max_score_at_entry),
    CHECK (raw_score IS NOT NULL OR normalized_score_pct IS NULL),
    PRIMARY KEY (institution_id, assessment_record_id),
    UNIQUE (institution_id, subject_enrollment_id, component_id, attempt_seq),
    FOREIGN KEY (institution_id, offering_id, subject_enrollment_id)
        REFERENCES subject_enrollments (institution_id, offering_id, subject_enrollment_id),
    FOREIGN KEY (institution_id, offering_id, component_id)
        REFERENCES assessment_components (institution_id, offering_id, component_id),
    FOREIGN KEY (institution_id, ingestion_batch_id)
        REFERENCES data_ingestion_batches (institution_id, ingestion_batch_id)
);

CREATE UNIQUE INDEX uq_assessment_records_initial_attempt
    ON assessment_records (institution_id, subject_enrollment_id, component_id)
    WHERE is_initial_attempt = 1;

CREATE TABLE final_subject_outcomes (
    institution_id        TEXT    NOT NULL,
    outcome_id            TEXT    NOT NULL,
    subject_enrollment_id TEXT    NOT NULL,
    ingestion_batch_id    TEXT    NOT NULL,
    outcome_type          TEXT    NOT NULL CHECK (
        outcome_type IN ('initial_regular', 'revaluation', 'supplementary', 'improvement')
    ),
    outcome_attempt_seq   INTEGER NOT NULL CHECK (outcome_attempt_seq >= 1),
    is_primary_first_sit  INTEGER NOT NULL CHECK (is_primary_first_sit IN (0, 1)),
    internal_final_score  REAL,
    internal_final_max    REAL    CHECK (internal_final_max IS NULL OR internal_final_max >= 0),
    external_final_score  REAL,
    external_final_max    REAL    CHECK (external_final_max IS NULL OR external_final_max >= 0),
    grace_marks_added     REAL    NOT NULL DEFAULT 0 CHECK (grace_marks_added >= 0),
    moderation_adjustment REAL    NOT NULL DEFAULT 0,
    total_score_raw       REAL    CHECK (total_score_raw IS NULL OR total_score_raw >= 0),
    total_score_pct       REAL    CHECK (total_score_pct IS NULL OR (total_score_pct BETWEEN 0 AND 100)),
    letter_grade          TEXT,
    grade_point           REAL    CHECK (grade_point IS NULL OR grade_point >= 0),
    credits_earned        REAL    NOT NULL CHECK (credits_earned >= 0),
    result_status         TEXT    NOT NULL CHECK (
        result_status IN ('pass', 'fail', 'absent', 'withdrawn', 'detained', 'incomplete')
    ),
    outcome_recorded_at   TEXT    NOT NULL,
    academic_rule_version TEXT    NOT NULL CHECK (length(academic_rule_version) >= 1),
    CHECK (is_primary_first_sit = 0 OR outcome_type = 'initial_regular'),
    CHECK (internal_final_score IS NULL OR internal_final_max IS NULL OR (internal_final_score >= 0 AND internal_final_score <= internal_final_max)),
    CHECK (external_final_score IS NULL OR external_final_max IS NULL OR (external_final_score >= 0 AND external_final_score <= external_final_max)),
    PRIMARY KEY (institution_id, outcome_id),
    UNIQUE (institution_id, subject_enrollment_id, outcome_type, outcome_attempt_seq),
    FOREIGN KEY (institution_id, subject_enrollment_id)
        REFERENCES subject_enrollments (institution_id, subject_enrollment_id),
    FOREIGN KEY (institution_id, ingestion_batch_id)
        REFERENCES data_ingestion_batches (institution_id, ingestion_batch_id)
);

CREATE UNIQUE INDEX uq_final_subject_outcomes_primary_first_sit
    ON final_subject_outcomes (institution_id, subject_enrollment_id)
    WHERE is_primary_first_sit = 1;

CREATE TABLE final_semester_outcomes (
    institution_id                 TEXT    NOT NULL,
    semester_outcome_id            TEXT    NOT NULL,
    semester_enrollment_id         TEXT    NOT NULL,
    ingestion_batch_id             TEXT    NOT NULL,
    outcome_revision_seq           INTEGER NOT NULL CHECK (outcome_revision_seq >= 1),
    outcome_event_type             TEXT    NOT NULL CHECK (
        outcome_event_type IN ('initial_declaration', 'revaluation', 'post_supplementary', 'correction')
    ),
    is_initial_declaration         INTEGER NOT NULL CHECK (is_initial_declaration IN (0, 1)),
    sgpa                           REAL    CHECK (sgpa IS NULL OR sgpa >= 0),
    cgpa_after_term                REAL    CHECK (cgpa_after_term IS NULL OR cgpa_after_term >= 0),
    credits_registered             REAL    NOT NULL CHECK (credits_registered >= 0),
    credits_earned                 REAL    NOT NULL CHECK (credits_earned >= 0),
    subjects_passed                INTEGER NOT NULL CHECK (subjects_passed >= 0),
    subjects_failed                INTEGER NOT NULL CHECK (subjects_failed >= 0),
    new_backlogs_count             INTEGER NOT NULL CHECK (new_backlogs_count >= 0),
    cumulative_backlogs_after_term INTEGER NOT NULL CHECK (cumulative_backlogs_after_term >= 0),
    semester_result_status         TEXT    NOT NULL CHECK (
        semester_result_status IN ('promoted', 'pass_all', 'pass_with_backlogs', 'detained', 'withdrawn', 'incomplete')
    ),
    detention_reason               TEXT    CHECK (
        detention_reason IS NULL OR detention_reason IN ('attendance_shortage', 'credit_deficit', 'disciplinary')
    ),
    outcome_recorded_at            TEXT    NOT NULL,
    academic_rule_version          TEXT    NOT NULL CHECK (length(academic_rule_version) >= 1),
    CHECK (is_initial_declaration = 0 OR (outcome_revision_seq = 1 AND outcome_event_type = 'initial_declaration')),
    CHECK (credits_earned <= credits_registered),
    PRIMARY KEY (institution_id, semester_outcome_id),
    UNIQUE (institution_id, semester_enrollment_id, outcome_revision_seq),
    FOREIGN KEY (institution_id, semester_enrollment_id)
        REFERENCES semester_enrollments (institution_id, semester_enrollment_id),
    FOREIGN KEY (institution_id, ingestion_batch_id)
        REFERENCES data_ingestion_batches (institution_id, ingestion_batch_id)
);

CREATE UNIQUE INDEX uq_final_semester_outcomes_initial_declaration
    ON final_semester_outcomes (institution_id, semester_enrollment_id)
    WHERE is_initial_declaration = 1;

-- =============================================================================
-- Targeted Relationship & Lookup Indexes
-- =============================================================================

CREATE INDEX idx_academic_regulations_active
    ON academic_regulations (institution_id, regulation_code, is_active);

CREATE INDEX idx_batches_regulation
    ON batches (institution_id, regulation_id);

CREATE INDEX idx_semesters_year
    ON semesters (institution_id, academic_year_id);

CREATE INDEX idx_subjects_regulation
    ON subjects (institution_id, regulation_id);

CREATE INDEX idx_course_offerings_lookup
    ON course_offerings (institution_id, semester_id, subject_id);

CREATE INDEX idx_course_offerings_batch
    ON course_offerings (institution_id, ingestion_batch_id);

CREATE INDEX idx_semester_enrollments_student
    ON semester_enrollments (institution_id, student_key);

CREATE INDEX idx_semester_enrollments_semester
    ON semester_enrollments (institution_id, semester_id);

CREATE INDEX idx_semester_enrollments_batch
    ON semester_enrollments (institution_id, ingestion_batch_id);

CREATE INDEX idx_semester_status_events_enr
    ON semester_status_events (institution_id, semester_enrollment_id, effective_timestamp);

CREATE INDEX idx_subject_enrollments_offering
    ON subject_enrollments (institution_id, offering_id);

CREATE INDEX idx_subject_enrollments_student
    ON subject_enrollments (institution_id, student_key);

CREATE INDEX idx_subject_enrollments_batch
    ON subject_enrollments (institution_id, ingestion_batch_id);

CREATE INDEX idx_enrollment_status_events_enr
    ON enrollment_status_events (institution_id, subject_enrollment_id, effective_timestamp);

CREATE INDEX idx_assessment_components_offering
    ON assessment_components (institution_id, offering_id, sequence_order);

CREATE INDEX idx_attendance_records_enr_as_of
    ON attendance_records (institution_id, subject_enrollment_id, as_of_timestamp);

CREATE INDEX idx_attendance_records_batch
    ON attendance_records (institution_id, ingestion_batch_id);

CREATE INDEX idx_assessment_records_enr_comp
    ON assessment_records (institution_id, subject_enrollment_id, component_id, attempt_seq);

CREATE INDEX idx_assessment_records_offering
    ON assessment_records (institution_id, offering_id);

CREATE INDEX idx_assessment_records_batch
    ON assessment_records (institution_id, ingestion_batch_id);

CREATE INDEX idx_final_subject_outcomes_enr_recorded
    ON final_subject_outcomes (institution_id, subject_enrollment_id, outcome_recorded_at);

CREATE INDEX idx_final_subject_outcomes_batch
    ON final_subject_outcomes (institution_id, ingestion_batch_id);

CREATE INDEX idx_final_semester_outcomes_enr_recorded
    ON final_semester_outcomes (institution_id, semester_enrollment_id, outcome_recorded_at);

CREATE INDEX idx_final_semester_outcomes_batch
    ON final_semester_outcomes (institution_id, ingestion_batch_id);

