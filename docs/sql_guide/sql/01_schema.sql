-- =====================================================================================================
-- RBQM practice database (SYNTHETIC DATA ONLY) - schema
-- PostgreSQL 13+.  Run from the sentrial project root:  psql -d rbqm -f docs/sql_guide/sql/01_schema.sql
--
-- Conventions (SQL Best Practices & Style Guide):
--   * snake_case, singular table names, no quoted identifiers, no reserved words as names
--   * surrogate primary key "id" (identity) + unique constraint on the business code
--   * every constraint is named: pk_<table>, fk_<table>_<parent>, uc_<table>_<column>, cc_<table>_<rule>
--   * vendor types: BOOLEAN for Y/N flags, DATE for dates, NUMERIC for rates, TEXT/VARCHAR(n) for text
--   * an index on every foreign key column (PostgreSQL does not create them automatically)
-- =====================================================================================================

DROP SCHEMA IF EXISTS rbqm CASCADE;
CREATE SCHEMA rbqm;

SET search_path = rbqm;

-- -----------------------------------------------------------------------------------------------------
-- Dimensions
-- -----------------------------------------------------------------------------------------------------
CREATE TABLE study (
    id                        INTEGER GENERATED ALWAYS AS IDENTITY,
    study_code                VARCHAR(20)  NOT NULL,
    study_title               VARCHAR(200) NOT NULL,
    phase                     VARCHAR(20)  NOT NULL,
    therapeutic_area          VARCHAR(50)  NOT NULL,
    indication                VARCHAR(100) NOT NULL,
    first_patient_in_date     DATE         NOT NULL,
    data_cut_date             DATE         NOT NULL,
    protocol_amendment_2_date DATE,
    planned_randomized_count  INTEGER      NOT NULL,
    is_synthetic              BOOLEAN      NOT NULL DEFAULT TRUE,
    CONSTRAINT pk_study PRIMARY KEY (id),
    CONSTRAINT uc_study_study_code UNIQUE (study_code),
    CONSTRAINT cc_study_dates CHECK (first_patient_in_date <= data_cut_date)
);

CREATE TABLE country (
    id           INTEGER GENERATED ALWAYS AS IDENTITY,
    country_code VARCHAR(3)  NOT NULL,
    country_name VARCHAR(60) NOT NULL,
    region_name  VARCHAR(30) NOT NULL,
    CONSTRAINT pk_country PRIMARY KEY (id),
    CONSTRAINT uc_country_country_code UNIQUE (country_code)
);

CREATE TABLE site (
    id                       INTEGER GENERATED ALWAYS AS IDENTITY,
    site_code                VARCHAR(10) NOT NULL,
    site_label               VARCHAR(30) NOT NULL,
    country_id               INTEGER     NOT NULL,
    investigator_code        VARCHAR(10) NOT NULL,
    site_type                VARCHAR(40) NOT NULL,
    activation_date          DATE        NOT NULL,
    planned_randomized_count INTEGER     NOT NULL,
    CONSTRAINT pk_site PRIMARY KEY (id),
    CONSTRAINT uc_site_site_code UNIQUE (site_code),
    CONSTRAINT fk_site_country FOREIGN KEY (country_id) REFERENCES country (id)
);
CREATE INDEX ix_site_country_id ON site (country_id);

-- "month" is a SQL keyword, so the calendar table is calendar_month.
CREATE TABLE calendar_month (
    id               INTEGER GENERATED ALWAYS AS IDENTITY,
    month_start_date DATE        NOT NULL,
    month_end_date   DATE        NOT NULL,
    month_label      VARCHAR(10) NOT NULL,
    month_index      INTEGER     NOT NULL,
    is_latest        BOOLEAN     NOT NULL DEFAULT FALSE,
    CONSTRAINT pk_calendar_month PRIMARY KEY (id),
    CONSTRAINT uc_calendar_month_start UNIQUE (month_start_date),
    CONSTRAINT cc_calendar_month_first_day CHECK (EXTRACT(DAY FROM month_start_date) = 1)
);

CREATE TABLE metric (
    id                      INTEGER GENERATED ALWAYS AS IDENTITY,
    metric_code             VARCHAR(10)  NOT NULL,
    metric_level            VARCHAR(10)  NOT NULL,
    metric_name             VARCHAR(100) NOT NULL,
    short_name              VARCHAR(30)  NOT NULL,
    rbqm_category           VARCHAR(30)  NOT NULL,
    numerator_definition    TEXT         NOT NULL,
    denominator_definition  TEXT         NOT NULL,
    unit                    VARCHAR(30)  NOT NULL,
    risk_direction          VARCHAR(4)   NOT NULL,
    window_definition       VARCHAR(30)  NOT NULL,
    method                  TEXT         NOT NULL,
    min_denominator         INTEGER      NOT NULL,
    warning_rule            TEXT         NOT NULL,
    action_rule             TEXT         NOT NULL,
    method_rationale        TEXT,
    CONSTRAINT pk_metric PRIMARY KEY (id),
    CONSTRAINT uc_metric_metric_code UNIQUE (metric_code),
    CONSTRAINT cc_metric_level CHECK (metric_level IN ('Study QTL', 'Site KRI')),
    CONSTRAINT cc_metric_direction CHECK (risk_direction IN ('up', 'down'))
);

-- -----------------------------------------------------------------------------------------------------
-- Record-level tables. The site is reached through subject; it is not repeated on the child tables.
-- -----------------------------------------------------------------------------------------------------
CREATE TABLE subject (
    id                     INTEGER GENERATED ALWAYS AS IDENTITY,
    subject_code           VARCHAR(12) NOT NULL,
    site_id                INTEGER     NOT NULL,
    consent_date           DATE        NOT NULL,
    icf_version            VARCHAR(10) NOT NULL,
    screening_date         DATE        NOT NULL,
    screening_outcome_date DATE        NOT NULL,
    screening_outcome      VARCHAR(20) NOT NULL,
    screen_fail_reason     VARCHAR(80),
    screen_fail_criterion  VARCHAR(10),
    is_randomized          BOOLEAN     NOT NULL,
    randomization_date     DATE,
    arm                    VARCHAR(30),
    dialysis_modality      VARCHAR(10) NOT NULL,
    subject_status         VARCHAR(20) NOT NULL,
    discontinuation_date   DATE,
    discontinuation_reason VARCHAR(50),
    completion_date        DATE,
    funnel_stage           VARCHAR(20) NOT NULL,
    CONSTRAINT pk_subject PRIMARY KEY (id),
    CONSTRAINT uc_subject_subject_code UNIQUE (subject_code),
    CONSTRAINT fk_subject_site FOREIGN KEY (site_id) REFERENCES site (id),
    CONSTRAINT cc_subject_outcome CHECK (screening_outcome IN ('Randomized', 'Screen failure')),
    CONSTRAINT cc_subject_randomization CHECK (is_randomized = (randomization_date IS NOT NULL))
);
CREATE INDEX ix_subject_site_id ON subject (site_id);
CREATE INDEX ix_subject_screening_date ON subject (screening_date);

CREATE TABLE visit (
    id                            INTEGER GENERATED ALWAYS AS IDENTITY,
    visit_code                    VARCHAR(15) NOT NULL,
    subject_id                    INTEGER     NOT NULL,
    visit_name                    VARCHAR(20) NOT NULL,
    visit_week                    INTEGER     NOT NULL,
    target_date                   DATE        NOT NULL,
    window_days                   INTEGER     NOT NULL,
    actual_date                   DATE,
    days_from_target              INTEGER,
    visit_status                  VARCHAR(20) NOT NULL,
    ecrf_entry_date               DATE,
    entry_lag_days                INTEGER,
    is_entered_late               BOOLEAN,
    crf_page_count                INTEGER     NOT NULL,
    is_primary_endpoint_visit     BOOLEAN     NOT NULL,
    is_primary_endpoint_collected BOOLEAN,
    CONSTRAINT pk_visit PRIMARY KEY (id),
    CONSTRAINT uc_visit_visit_code UNIQUE (visit_code),
    CONSTRAINT fk_visit_subject FOREIGN KEY (subject_id) REFERENCES subject (id),
    CONSTRAINT cc_visit_status CHECK (visit_status IN ('In window', 'Out of window', 'Missed'))
);
CREATE INDEX ix_visit_subject_id ON visit (subject_id);
CREATE INDEX ix_visit_target_date ON visit (target_date);

CREATE TABLE protocol_deviation (
    id                  INTEGER GENERATED ALWAYS AS IDENTITY,
    deviation_code      VARCHAR(12) NOT NULL,
    subject_id          INTEGER     NOT NULL,
    visit_id            INTEGER,
    deviation_date      DATE        NOT NULL,
    category            VARCHAR(40) NOT NULL,
    description         TEXT        NOT NULL,
    is_important        BOOLEAN     NOT NULL,
    is_informed_consent BOOLEAN     NOT NULL,
    amendment_period    VARCHAR(20) NOT NULL,
    CONSTRAINT pk_protocol_deviation PRIMARY KEY (id),
    CONSTRAINT uc_protocol_deviation_code UNIQUE (deviation_code),
    CONSTRAINT fk_protocol_deviation_subject FOREIGN KEY (subject_id) REFERENCES subject (id),
    CONSTRAINT fk_protocol_deviation_visit FOREIGN KEY (visit_id) REFERENCES visit (id)
);
CREATE INDEX ix_protocol_deviation_subject_id ON protocol_deviation (subject_id);
CREATE INDEX ix_protocol_deviation_visit_id ON protocol_deviation (visit_id);
CREATE INDEX ix_protocol_deviation_date ON protocol_deviation (deviation_date);

CREATE TABLE adverse_event (
    id                 INTEGER GENERATED ALWAYS AS IDENTITY,
    ae_code            VARCHAR(12)   NOT NULL,
    subject_id         INTEGER       NOT NULL,
    onset_date         DATE          NOT NULL,
    awareness_date     DATE          NOT NULL,
    report_date        DATE,
    report_delay_hours NUMERIC(7, 1),
    is_serious         BOOLEAN       NOT NULL,
    is_reported_late   BOOLEAN,
    soc                VARCHAR(60)   NOT NULL,
    preferred_term     VARCHAR(60)   NOT NULL,
    severity           VARCHAR(10)   NOT NULL,
    causality          VARCHAR(20)   NOT NULL,
    CONSTRAINT pk_adverse_event PRIMARY KEY (id),
    CONSTRAINT uc_adverse_event_ae_code UNIQUE (ae_code),
    CONSTRAINT fk_adverse_event_subject FOREIGN KEY (subject_id) REFERENCES subject (id),
    CONSTRAINT cc_adverse_event_dates CHECK (onset_date <= awareness_date),
    CONSTRAINT cc_adverse_event_severity CHECK (severity IN ('Mild', 'Moderate', 'Severe'))
);
CREATE INDEX ix_adverse_event_subject_id ON adverse_event (subject_id);
CREATE INDEX ix_adverse_event_awareness_date ON adverse_event (awareness_date);

-- "query" would be confusing as a table name, so data queries live in data_query.
CREATE TABLE data_query (
    id              INTEGER GENERATED ALWAYS AS IDENTITY,
    query_code      VARCHAR(12) NOT NULL,
    visit_id        INTEGER     NOT NULL,
    query_type      VARCHAR(10) NOT NULL,
    opened_date     DATE        NOT NULL,
    closed_date     DATE,
    query_status    VARCHAR(10) NOT NULL,
    age_days        INTEGER     NOT NULL,
    is_aged_over_30 BOOLEAN     NOT NULL,
    CONSTRAINT pk_data_query PRIMARY KEY (id),
    CONSTRAINT uc_data_query_query_code UNIQUE (query_code),
    CONSTRAINT fk_data_query_visit FOREIGN KEY (visit_id) REFERENCES visit (id),
    CONSTRAINT cc_data_query_status CHECK (query_status IN ('Open', 'Closed')),
    CONSTRAINT cc_data_query_closed CHECK ((query_status = 'Closed') = (closed_date IS NOT NULL))
);
CREATE INDEX ix_data_query_visit_id ON data_query (visit_id);
CREATE INDEX ix_data_query_opened_date ON data_query (opened_date);

CREATE TABLE site_enrollment_month (
    id                     INTEGER GENERATED ALWAYS AS IDENTITY,
    site_id                INTEGER       NOT NULL,
    calendar_month_id      INTEGER       NOT NULL,
    screened_count         INTEGER       NOT NULL,
    randomized_count       INTEGER       NOT NULL,
    planned_randomized_cum NUMERIC(6, 1) NOT NULL,
    actual_randomized_cum  INTEGER       NOT NULL,
    actual_vs_plan_ratio   NUMERIC(6, 3),
    CONSTRAINT pk_site_enrollment_month PRIMARY KEY (id),
    CONSTRAINT uc_site_enrollment_month UNIQUE (site_id, calendar_month_id),
    CONSTRAINT fk_site_enrollment_month_site FOREIGN KEY (site_id) REFERENCES site (id),
    CONSTRAINT fk_site_enrollment_month_month FOREIGN KEY (calendar_month_id) REFERENCES calendar_month (id)
);
CREATE INDEX ix_site_enrollment_month_month ON site_enrollment_month (calendar_month_id);

-- -----------------------------------------------------------------------------------------------------
-- QTL / KRI results (pre-computed by generate.py)
-- -----------------------------------------------------------------------------------------------------
CREATE TABLE historical_qtl_month (
    id                    INTEGER GENERATED ALWAYS AS IDENTITY,
    historical_study_code VARCHAR(20)   NOT NULL,
    metric_id             INTEGER       NOT NULL,
    study_month_index     INTEGER       NOT NULL,
    numerator_count       INTEGER       NOT NULL,
    denominator_count     INTEGER       NOT NULL,
    rate_pct              NUMERIC(7, 3),
    is_used_in_baseline   BOOLEAN       NOT NULL,
    CONSTRAINT pk_historical_qtl_month PRIMARY KEY (id),
    CONSTRAINT uc_historical_qtl_month UNIQUE (historical_study_code, metric_id, study_month_index),
    CONSTRAINT fk_historical_qtl_month_metric FOREIGN KEY (metric_id) REFERENCES metric (id)
);
CREATE INDEX ix_historical_qtl_month_metric_id ON historical_qtl_month (metric_id);

CREATE TABLE qtl_baseline (
    id               INTEGER GENERATED ALWAYS AS IDENTITY,
    study_id         INTEGER       NOT NULL,
    metric_id        INTEGER       NOT NULL,
    point_count      INTEGER       NOT NULL,
    baseline_pct     NUMERIC(7, 3) NOT NULL,
    phi              NUMERIC(7, 3) NOT NULL,
    phi_ci_low       NUMERIC(7, 3),
    phi_ci_high      NUMERIC(7, 3),
    p_overdispersion DOUBLE PRECISION,
    rho              NUMERIC(9, 6),
    se_baseline_pct  NUMERIC(7, 3),
    drift_p          DOUBLE PRECISION,
    baseline_note    TEXT,
    CONSTRAINT pk_qtl_baseline PRIMARY KEY (id),
    CONSTRAINT uc_qtl_baseline UNIQUE (study_id, metric_id),
    CONSTRAINT fk_qtl_baseline_study FOREIGN KEY (study_id) REFERENCES study (id),
    CONSTRAINT fk_qtl_baseline_metric FOREIGN KEY (metric_id) REFERENCES metric (id)
);
CREATE INDEX ix_qtl_baseline_metric_id ON qtl_baseline (metric_id);

-- p-values (tail_p, q_value) can be as small as 1e-12, so they use DOUBLE PRECISION; rates use NUMERIC.
CREATE TABLE qtl_result (
    id                INTEGER GENERATED ALWAYS AS IDENTITY,
    study_id          INTEGER       NOT NULL,
    metric_id         INTEGER       NOT NULL,
    calendar_month_id INTEGER       NOT NULL,
    series            VARCHAR(10)   NOT NULL,
    numerator_count   INTEGER       NOT NULL,
    denominator_count INTEGER       NOT NULL,
    rate_pct          NUMERIC(7, 3),
    baseline_pct      NUMERIC(7, 3) NOT NULL,
    ratio_to_baseline NUMERIC(7, 3),
    warning_limit_pct NUMERIC(7, 3),
    action_limit_pct  NUMERIC(7, 3),
    tail_p            DOUBLE PRECISION,
    status            VARCHAR(12)   NOT NULL,
    status_rule       VARCHAR(40),
    status_score      SMALLINT      NOT NULL,
    ewma_pct          NUMERIC(7, 3),
    ewma_limit2_pct   NUMERIC(7, 3),
    ewma_limit3_pct   NUMERIC(7, 3),
    is_ewma_signal    BOOLEAN,
    CONSTRAINT pk_qtl_result PRIMARY KEY (id),
    CONSTRAINT uc_qtl_result UNIQUE (study_id, metric_id, calendar_month_id, series),
    CONSTRAINT fk_qtl_result_study FOREIGN KEY (study_id) REFERENCES study (id),
    CONSTRAINT fk_qtl_result_metric FOREIGN KEY (metric_id) REFERENCES metric (id),
    CONSTRAINT fk_qtl_result_month FOREIGN KEY (calendar_month_id) REFERENCES calendar_month (id),
    CONSTRAINT cc_qtl_result_series CHECK (series IN ('Monthly', 'Cumulative')),
    CONSTRAINT cc_qtl_result_status CHECK (status IN ('OK', 'Warning', 'Action', 'Insufficient'))
);
CREATE INDEX ix_qtl_result_metric_id ON qtl_result (metric_id);
CREATE INDEX ix_qtl_result_month_id ON qtl_result (calendar_month_id);

CREATE TABLE kri_result (
    id                   INTEGER GENERATED ALWAYS AS IDENTITY,
    site_id              INTEGER        NOT NULL,
    metric_id            INTEGER        NOT NULL,
    calendar_month_id    INTEGER        NOT NULL,
    numerator_value      NUMERIC(10, 2) NOT NULL,
    denominator_value    NUMERIC(10, 2) NOT NULL,
    site_value           NUMERIC(10, 3),
    reference_value      NUMERIC(10, 3),
    expected_value       NUMERIC(10, 3),
    observed_to_expected NUMERIC(10, 3),
    z_score              NUMERIC(8, 3),
    tail_p               DOUBLE PRECISION,
    q_value              DOUBLE PRECISION,
    rag                  VARCHAR(12)    NOT NULL,
    rag_score            SMALLINT       NOT NULL,
    CONSTRAINT pk_kri_result PRIMARY KEY (id),
    CONSTRAINT uc_kri_result UNIQUE (site_id, metric_id, calendar_month_id),
    CONSTRAINT fk_kri_result_site FOREIGN KEY (site_id) REFERENCES site (id),
    CONSTRAINT fk_kri_result_metric FOREIGN KEY (metric_id) REFERENCES metric (id),
    CONSTRAINT fk_kri_result_month FOREIGN KEY (calendar_month_id) REFERENCES calendar_month (id),
    CONSTRAINT cc_kri_result_rag CHECK (rag IN ('Green', 'Amber', 'Red', 'Insufficient'))
);
CREATE INDEX ix_kri_result_metric_month ON kri_result (metric_id, calendar_month_id);
CREATE INDEX ix_kri_result_month_id ON kri_result (calendar_month_id);

CREATE TABLE site_risk_summary (
    id              INTEGER GENERATED ALWAYS AS IDENTITY,
    site_id         INTEGER     NOT NULL,
    red_kri_count   INTEGER     NOT NULL,
    amber_kri_count INTEGER     NOT NULL,
    risk_score      INTEGER     NOT NULL,
    risk_rank       INTEGER     NOT NULL,
    overall_rag     VARCHAR(10) NOT NULL,
    top_metric_id   INTEGER,
    CONSTRAINT pk_site_risk_summary PRIMARY KEY (id),
    CONSTRAINT uc_site_risk_summary_site UNIQUE (site_id),
    CONSTRAINT fk_site_risk_summary_site FOREIGN KEY (site_id) REFERENCES site (id),
    CONSTRAINT fk_site_risk_summary_metric FOREIGN KEY (top_metric_id) REFERENCES metric (id)
);
CREATE INDEX ix_site_risk_summary_top_metric ON site_risk_summary (top_metric_id);

-- -----------------------------------------------------------------------------------------------------
-- Answer key of injected signals. The CSV column expected_metrics holds a comma-separated list; it is
-- normalised into the bridge table signal_expected_metric (one piece of information per field).
-- -----------------------------------------------------------------------------------------------------
CREATE TABLE quality_signal (
    id               INTEGER GENERATED ALWAYS AS IDENTITY,
    signal_code      VARCHAR(5)   NOT NULL,
    signal_name      VARCHAR(100) NOT NULL,
    scope            VARCHAR(10)  NOT NULL,
    site_id          INTEGER,
    start_month_date DATE         NOT NULL,
    mechanism        TEXT         NOT NULL,
    effect_size      TEXT         NOT NULL,
    story            TEXT         NOT NULL,
    CONSTRAINT pk_quality_signal PRIMARY KEY (id),
    CONSTRAINT uc_quality_signal_code UNIQUE (signal_code),
    CONSTRAINT fk_quality_signal_site FOREIGN KEY (site_id) REFERENCES site (id),
    CONSTRAINT cc_quality_signal_scope CHECK (
        (scope = 'Study' AND site_id IS NULL)
        OR (scope = 'Site' AND site_id IS NOT NULL)
    )
);
CREATE INDEX ix_quality_signal_site_id ON quality_signal (site_id);

CREATE TABLE signal_expected_metric (
    id                INTEGER GENERATED ALWAYS AS IDENTITY,
    quality_signal_id INTEGER NOT NULL,
    metric_id         INTEGER NOT NULL,
    CONSTRAINT pk_signal_expected_metric PRIMARY KEY (id),
    CONSTRAINT uc_signal_expected_metric UNIQUE (quality_signal_id, metric_id),
    CONSTRAINT fk_signal_expected_metric_signal FOREIGN KEY (quality_signal_id) REFERENCES quality_signal (id),
    CONSTRAINT fk_signal_expected_metric_metric FOREIGN KEY (metric_id) REFERENCES metric (id)
);
CREATE INDEX ix_signal_expected_metric_metric ON signal_expected_metric (metric_id);

CREATE TABLE signal_detection (
    id                      INTEGER GENERATED ALWAYS AS IDENTITY,
    quality_signal_id       INTEGER     NOT NULL,
    metric_id               INTEGER     NOT NULL,
    site_id                 INTEGER,
    first_flag_month_date   DATE,
    first_action_month_date DATE,
    months_to_flag          INTEGER,
    months_to_action        INTEGER,
    is_detected             BOOLEAN     NOT NULL,
    latest_status           VARCHAR(12) NOT NULL,
    CONSTRAINT pk_signal_detection PRIMARY KEY (id),
    CONSTRAINT uc_signal_detection UNIQUE (quality_signal_id, metric_id),
    CONSTRAINT fk_signal_detection_signal FOREIGN KEY (quality_signal_id) REFERENCES quality_signal (id),
    CONSTRAINT fk_signal_detection_metric FOREIGN KEY (metric_id) REFERENCES metric (id),
    CONSTRAINT fk_signal_detection_site FOREIGN KEY (site_id) REFERENCES site (id)
);
CREATE INDEX ix_signal_detection_metric_id ON signal_detection (metric_id);
CREATE INDEX ix_signal_detection_site_id ON signal_detection (site_id);
