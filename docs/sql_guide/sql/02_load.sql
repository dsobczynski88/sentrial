-- =====================================================================================================
-- RBQM practice database (SYNTHETIC DATA ONLY) - load the CSV files
-- Run from the sentrial project root (the \copy paths are relative to the current directory):
--     psql -d rbqm -f docs/sql_guide/sql/02_load.sql
--
-- Pattern: 1) \copy each CSV as-is into a TEXT-only staging table,
--          2) INSERT ... SELECT into the typed tables, casting types and swapping business codes for
--             surrogate keys with joins,
--          3) drop the staging schema and refresh planner statistics.
-- \copy runs on the client, so no superuser rights or server file access are needed.
-- =====================================================================================================
\set ON_ERROR_STOP on

BEGIN;

DROP SCHEMA IF EXISTS staging CASCADE;
CREATE SCHEMA staging;

-- -----------------------------------------------------------------------------------------------------
-- 1) Staging tables: same column names and order as the CSV headers, everything TEXT.
-- -----------------------------------------------------------------------------------------------------
CREATE TABLE staging.dim_study (study_id TEXT, study_title TEXT, phase TEXT, therapeutic_area TEXT, indication TEXT,
    first_patient_in TEXT, data_cut TEXT, protocol_amendment_2 TEXT, planned_randomized TEXT, synthetic TEXT);
CREATE TABLE staging.dim_country (country_code TEXT, country TEXT, region TEXT);
CREATE TABLE staging.dim_site (site_id TEXT, site_label TEXT, country_code TEXT, investigator_id TEXT, site_type TEXT,
    activation_date TEXT, planned_randomized TEXT);
CREATE TABLE staging.dim_month (month TEXT, month_label TEXT, month_index TEXT, month_end TEXT, is_latest TEXT);
CREATE TABLE staging.dim_metric (metric_id TEXT, level TEXT, metric_name TEXT, short_name TEXT, rbqm_category TEXT,
    numerator TEXT, denominator TEXT, unit TEXT, direction TEXT, "window" TEXT, method TEXT, min_denominator TEXT,
    warning_rule TEXT, action_rule TEXT, method_rationale TEXT);
CREATE TABLE staging.subjects (subject_id TEXT, site_id TEXT, consent_date TEXT, icf_version TEXT, screening_date TEXT,
    screening_month TEXT, screening_outcome_date TEXT, screening_outcome TEXT, screen_fail_reason TEXT,
    screen_fail_criterion TEXT, randomized TEXT, randomization_date TEXT, arm TEXT, dialysis_modality TEXT,
    subject_status TEXT, discontinuation_date TEXT, discontinuation_reason TEXT, completion_date TEXT,
    funnel_stage TEXT);
CREATE TABLE staging.visits (visit_id TEXT, subject_id TEXT, site_id TEXT, visit_name TEXT, visit_week TEXT,
    target_date TEXT, visit_month TEXT, window_days TEXT, actual_date TEXT, days_from_target TEXT, visit_status TEXT,
    ecrf_entry_date TEXT, entry_lag_days TEXT, entered_late TEXT, crf_pages TEXT, primary_endpoint_visit TEXT,
    primary_endpoint_collected TEXT);
CREATE TABLE staging.protocol_deviations (pd_id TEXT, subject_id TEXT, site_id TEXT, visit_id TEXT, pd_date TEXT,
    pd_month TEXT, category TEXT, description TEXT, important TEXT, informed_consent TEXT, amendment_period TEXT);
CREATE TABLE staging.adverse_events (ae_id TEXT, subject_id TEXT, site_id TEXT, onset_date TEXT, awareness_date TEXT,
    awareness_month TEXT, report_date TEXT, report_delay_hours TEXT, serious TEXT, reported_late TEXT, soc TEXT,
    preferred_term TEXT, severity TEXT, related TEXT);
CREATE TABLE staging.queries (query_id TEXT, subject_id TEXT, site_id TEXT, visit_id TEXT, query_type TEXT,
    opened_date TEXT, opened_month TEXT, closed_date TEXT, query_status TEXT, age_days TEXT, aged_over_30 TEXT);
CREATE TABLE staging.enrollment_tracking (site_id TEXT, month TEXT, screened TEXT, randomized TEXT,
    planned_randomized_cum TEXT, actual_randomized_cum TEXT, actual_vs_plan TEXT);
CREATE TABLE staging.historical_qtl_monthly (historical_study_id TEXT, metric_id TEXT, study_month_index TEXT, x TEXT,
    n TEXT, rate_pct TEXT, used_in_baseline TEXT);
CREATE TABLE staging.qtl_baseline (study_id TEXT, metric_id TEXT, points TEXT, baseline_pct TEXT, phi TEXT,
    phi_ci_low TEXT, phi_ci_high TEXT, p_overdispersion TEXT, rho TEXT, se_baseline_pct TEXT, drift_p TEXT,
    baseline_months_note TEXT);
CREATE TABLE staging.qtl_monthly (study_id TEXT, metric_id TEXT, month TEXT, series TEXT, x TEXT, n TEXT,
    rate_pct TEXT, baseline_pct TEXT, ratio_to_baseline TEXT, warning_limit_pct TEXT, action_limit_pct TEXT,
    tail_p TEXT, status TEXT, status_rule TEXT, status_score TEXT, ewma_pct TEXT, ewma_limit2_pct TEXT,
    ewma_limit3_pct TEXT, ewma_signal TEXT, is_latest TEXT);
CREATE TABLE staging.kri_site_monthly (site_id TEXT, metric_id TEXT, month TEXT, numerator TEXT, denominator TEXT,
    site_value TEXT, reference_value TEXT, expected TEXT, observed_to_expected TEXT, z_score TEXT, tail_p TEXT,
    q_value TEXT, rag TEXT, rag_score TEXT, is_latest TEXT);
CREATE TABLE staging.site_risk_summary (site_id TEXT, red_kris TEXT, amber_kris TEXT, risk_score TEXT,
    risk_rank TEXT, overall_rag TEXT, top_kri TEXT);
CREATE TABLE staging.signals_answer_key (signal_id TEXT, signal_name TEXT, scope TEXT, site_id TEXT,
    start_month TEXT, mechanism TEXT, effect_size TEXT, expected_metrics TEXT, story TEXT);
CREATE TABLE staging.signal_detection (signal_id TEXT, signal_name TEXT, metric_id TEXT, site_id TEXT,
    start_month TEXT, first_flag_month TEXT, first_action_month TEXT, months_to_flag TEXT, months_to_action TEXT,
    detected TEXT, latest_status TEXT);

-- With FORMAT csv an unquoted empty field arrives as NULL, so blanks need no special handling.
\copy staging.dim_study FROM 'data/dim_study.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.dim_country FROM 'data/dim_country.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.dim_site FROM 'data/dim_site.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.dim_month FROM 'data/dim_month.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.dim_metric FROM 'data/dim_metric.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.subjects FROM 'data/subjects.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.visits FROM 'data/visits.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.protocol_deviations FROM 'data/protocol_deviations.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.adverse_events FROM 'data/adverse_events.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.queries FROM 'data/queries.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.enrollment_tracking FROM 'data/enrollment_tracking.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.historical_qtl_monthly FROM 'data/historical_qtl_monthly.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.qtl_baseline FROM 'data/qtl_baseline.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.qtl_monthly FROM 'data/qtl_monthly.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.kri_site_monthly FROM 'data/kri_site_monthly.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.site_risk_summary FROM 'data/site_risk_summary.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.signals_answer_key FROM 'data/signals_answer_key.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy staging.signal_detection FROM 'data/signal_detection.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')

-- -----------------------------------------------------------------------------------------------------
-- 2) Typed load. Parents first, so every foreign key can be resolved with a join on the business code.
-- -----------------------------------------------------------------------------------------------------
SET search_path = rbqm;

INSERT INTO study (
    study_code,
    study_title,
    phase,
    therapeutic_area,
    indication,
    first_patient_in_date,
    data_cut_date,
    protocol_amendment_2_date,
    planned_randomized_count,
    is_synthetic
)
SELECT
    ds.study_id,
    ds.study_title,
    ds.phase,
    ds.therapeutic_area,
    ds.indication,
    ds.first_patient_in::DATE,
    ds.data_cut::DATE,
    ds.protocol_amendment_2::DATE,
    ds.planned_randomized::INTEGER,
    ds.synthetic = 'SYNTHETIC'
FROM staging.dim_study AS ds;

INSERT INTO country (
    country_code,
    country_name,
    region_name
)
SELECT
    dc.country_code,
    dc.country,
    dc.region
FROM staging.dim_country AS dc;

INSERT INTO site (
    site_code,
    site_label,
    country_id,
    investigator_code,
    site_type,
    activation_date,
    planned_randomized_count
)
SELECT
    dsi.site_id,
    dsi.site_label,
    c.id,
    dsi.investigator_id,
    dsi.site_type,
    dsi.activation_date::DATE,
    dsi.planned_randomized::INTEGER
FROM staging.dim_site AS dsi
INNER JOIN country AS c
    ON c.country_code = dsi.country_code;

INSERT INTO calendar_month (
    month_start_date,
    month_end_date,
    month_label,
    month_index,
    is_latest
)
SELECT
    dm.month::DATE,
    dm.month_end::DATE,
    dm.month_label,
    dm.month_index::INTEGER,
    dm.is_latest = 'Y'
FROM staging.dim_month AS dm;

INSERT INTO metric (
    metric_code,
    metric_level,
    metric_name,
    short_name,
    rbqm_category,
    numerator_definition,
    denominator_definition,
    unit,
    risk_direction,
    window_definition,
    method,
    min_denominator,
    warning_rule,
    action_rule,
    method_rationale
)
SELECT
    dme.metric_id,
    dme.level,
    dme.metric_name,
    dme.short_name,
    dme.rbqm_category,
    dme.numerator,
    dme.denominator,
    dme.unit,
    dme.direction,
    dme."window",
    dme.method,
    dme.min_denominator::INTEGER,
    dme.warning_rule,
    dme.action_rule,
    dme.method_rationale
FROM staging.dim_metric AS dme;

INSERT INTO subject (
    subject_code,
    site_id,
    consent_date,
    icf_version,
    screening_date,
    screening_outcome_date,
    screening_outcome,
    screen_fail_reason,
    screen_fail_criterion,
    is_randomized,
    randomization_date,
    arm,
    dialysis_modality,
    subject_status,
    discontinuation_date,
    discontinuation_reason,
    completion_date,
    funnel_stage
)
SELECT
    ss.subject_id,
    si.id,
    ss.consent_date::DATE,
    ss.icf_version,
    ss.screening_date::DATE,
    ss.screening_outcome_date::DATE,
    ss.screening_outcome,
    ss.screen_fail_reason,
    ss.screen_fail_criterion,
    ss.randomized = 'Y',
    ss.randomization_date::DATE,
    ss.arm,
    ss.dialysis_modality,
    ss.subject_status,
    ss.discontinuation_date::DATE,
    ss.discontinuation_reason,
    ss.completion_date::DATE,
    ss.funnel_stage
FROM staging.subjects AS ss
INNER JOIN site AS si
    ON si.site_code = ss.site_id;

INSERT INTO visit (
    visit_code,
    subject_id,
    visit_name,
    visit_week,
    target_date,
    window_days,
    actual_date,
    days_from_target,
    visit_status,
    ecrf_entry_date,
    entry_lag_days,
    is_entered_late,
    crf_page_count,
    is_primary_endpoint_visit,
    is_primary_endpoint_collected
)
SELECT
    sv.visit_id,
    su.id,
    sv.visit_name,
    sv.visit_week::INTEGER,
    sv.target_date::DATE,
    sv.window_days::INTEGER,
    sv.actual_date::DATE,
    sv.days_from_target::INTEGER,
    sv.visit_status,
    sv.ecrf_entry_date::DATE,
    sv.entry_lag_days::INTEGER,
    sv.entered_late = 'Y',
    sv.crf_pages::INTEGER,
    sv.primary_endpoint_visit = 'Y',
    sv.primary_endpoint_collected = 'Y'
FROM staging.visits AS sv
INNER JOIN subject AS su
    ON su.subject_code = sv.subject_id;

-- Consent deviations have no visit, so the visit join is a LEFT JOIN.
INSERT INTO protocol_deviation (
    deviation_code,
    subject_id,
    visit_id,
    deviation_date,
    category,
    description,
    is_important,
    is_informed_consent,
    amendment_period
)
SELECT
    spd.pd_id,
    su.id,
    v.id,
    spd.pd_date::DATE,
    spd.category,
    spd.description,
    spd.important = 'Y',
    spd.informed_consent = 'Y',
    spd.amendment_period
FROM staging.protocol_deviations AS spd
INNER JOIN subject AS su
    ON su.subject_code = spd.subject_id
LEFT JOIN visit AS v
    ON v.visit_code = spd.visit_id;

INSERT INTO adverse_event (
    ae_code,
    subject_id,
    onset_date,
    awareness_date,
    report_date,
    report_delay_hours,
    is_serious,
    is_reported_late,
    soc,
    preferred_term,
    severity,
    causality
)
SELECT
    sae.ae_id,
    su.id,
    sae.onset_date::DATE,
    sae.awareness_date::DATE,
    sae.report_date::DATE,
    sae.report_delay_hours::NUMERIC,
    sae.serious = 'Y',
    sae.reported_late = 'Y',
    sae.soc,
    sae.preferred_term,
    sae.severity,
    sae.related
FROM staging.adverse_events AS sae
INNER JOIN subject AS su
    ON su.subject_code = sae.subject_id;

INSERT INTO data_query (
    query_code,
    visit_id,
    query_type,
    opened_date,
    closed_date,
    query_status,
    age_days,
    is_aged_over_30
)
SELECT
    sq.query_id,
    v.id,
    sq.query_type,
    sq.opened_date::DATE,
    sq.closed_date::DATE,
    sq.query_status,
    sq.age_days::INTEGER,
    sq.aged_over_30 = 'Y'
FROM staging.queries AS sq
INNER JOIN visit AS v
    ON v.visit_code = sq.visit_id;

INSERT INTO site_enrollment_month (
    site_id,
    calendar_month_id,
    screened_count,
    randomized_count,
    planned_randomized_cum,
    actual_randomized_cum,
    actual_vs_plan_ratio
)
SELECT
    si.id,
    cm.id,
    se.screened::INTEGER,
    se.randomized::INTEGER,
    se.planned_randomized_cum::NUMERIC,
    se.actual_randomized_cum::INTEGER,
    se.actual_vs_plan::NUMERIC
FROM staging.enrollment_tracking AS se
INNER JOIN site AS si
    ON si.site_code = se.site_id
INNER JOIN calendar_month AS cm
    ON cm.month_start_date = se.month::DATE;

INSERT INTO historical_qtl_month (
    historical_study_code,
    metric_id,
    study_month_index,
    numerator_count,
    denominator_count,
    rate_pct,
    is_used_in_baseline
)
SELECT
    sh.historical_study_id,
    m.id,
    sh.study_month_index::INTEGER,
    sh.x::INTEGER,
    sh.n::INTEGER,
    sh.rate_pct::NUMERIC,
    sh.used_in_baseline = 'Y'
FROM staging.historical_qtl_monthly AS sh
INNER JOIN metric AS m
    ON m.metric_code = sh.metric_id;

INSERT INTO qtl_baseline (
    study_id,
    metric_id,
    point_count,
    baseline_pct,
    phi,
    phi_ci_low,
    phi_ci_high,
    p_overdispersion,
    rho,
    se_baseline_pct,
    drift_p,
    baseline_note
)
SELECT
    st.id,
    m.id,
    sb.points::INTEGER,
    sb.baseline_pct::NUMERIC,
    sb.phi::NUMERIC,
    sb.phi_ci_low::NUMERIC,
    sb.phi_ci_high::NUMERIC,
    sb.p_overdispersion::DOUBLE PRECISION,
    sb.rho::NUMERIC,
    sb.se_baseline_pct::NUMERIC,
    sb.drift_p::DOUBLE PRECISION,
    sb.baseline_months_note
FROM staging.qtl_baseline AS sb
INNER JOIN study AS st
    ON st.study_code = sb.study_id
INNER JOIN metric AS m
    ON m.metric_code = sb.metric_id;

INSERT INTO qtl_result (
    study_id,
    metric_id,
    calendar_month_id,
    series,
    numerator_count,
    denominator_count,
    rate_pct,
    baseline_pct,
    ratio_to_baseline,
    warning_limit_pct,
    action_limit_pct,
    tail_p,
    status,
    status_rule,
    status_score,
    ewma_pct,
    ewma_limit2_pct,
    ewma_limit3_pct,
    is_ewma_signal
)
SELECT
    st.id,
    m.id,
    cm.id,
    sqm.series,
    sqm.x::INTEGER,
    sqm.n::INTEGER,
    sqm.rate_pct::NUMERIC,
    sqm.baseline_pct::NUMERIC,
    sqm.ratio_to_baseline::NUMERIC,
    sqm.warning_limit_pct::NUMERIC,
    sqm.action_limit_pct::NUMERIC,
    sqm.tail_p::DOUBLE PRECISION,
    sqm.status,
    sqm.status_rule,
    sqm.status_score::SMALLINT,
    sqm.ewma_pct::NUMERIC,
    sqm.ewma_limit2_pct::NUMERIC,
    sqm.ewma_limit3_pct::NUMERIC,
    sqm.ewma_signal = 'Y'
FROM staging.qtl_monthly AS sqm
INNER JOIN study AS st
    ON st.study_code = sqm.study_id
INNER JOIN metric AS m
    ON m.metric_code = sqm.metric_id
INNER JOIN calendar_month AS cm
    ON cm.month_start_date = sqm.month::DATE;

INSERT INTO kri_result (
    site_id,
    metric_id,
    calendar_month_id,
    numerator_value,
    denominator_value,
    site_value,
    reference_value,
    expected_value,
    observed_to_expected,
    z_score,
    tail_p,
    q_value,
    rag,
    rag_score
)
SELECT
    si.id,
    m.id,
    cm.id,
    sk.numerator::NUMERIC,
    sk.denominator::NUMERIC,
    sk.site_value::NUMERIC,
    sk.reference_value::NUMERIC,
    sk.expected::NUMERIC,
    sk.observed_to_expected::NUMERIC,
    sk.z_score::NUMERIC,
    sk.tail_p::DOUBLE PRECISION,
    sk.q_value::DOUBLE PRECISION,
    sk.rag,
    sk.rag_score::SMALLINT
FROM staging.kri_site_monthly AS sk
INNER JOIN site AS si
    ON si.site_code = sk.site_id
INNER JOIN metric AS m
    ON m.metric_code = sk.metric_id
INNER JOIN calendar_month AS cm
    ON cm.month_start_date = sk.month::DATE;

INSERT INTO site_risk_summary (
    site_id,
    red_kri_count,
    amber_kri_count,
    risk_score,
    risk_rank,
    overall_rag,
    top_metric_id
)
SELECT
    si.id,
    sr.red_kris::INTEGER,
    sr.amber_kris::INTEGER,
    sr.risk_score::INTEGER,
    sr.risk_rank::INTEGER,
    sr.overall_rag,
    m.id
FROM staging.site_risk_summary AS sr
INNER JOIN site AS si
    ON si.site_code = sr.site_id
LEFT JOIN metric AS m
    ON m.metric_code = sr.top_kri;

INSERT INTO quality_signal (
    signal_code,
    signal_name,
    scope,
    site_id,
    start_month_date,
    mechanism,
    effect_size,
    story
)
SELECT
    sak.signal_id,
    sak.signal_name,
    sak.scope,
    si.id,
    sak.start_month::DATE,
    sak.mechanism,
    sak.effect_size,
    sak.story
FROM staging.signals_answer_key AS sak
LEFT JOIN site AS si
    ON si.site_code = sak.site_id;

-- One row per signal and expected metric: split the comma-separated list into rows.
INSERT INTO signal_expected_metric (
    quality_signal_id,
    metric_id
)
SELECT
    qs.id,
    m.id
FROM staging.signals_answer_key AS sak
CROSS JOIN LATERAL regexp_split_to_table(sak.expected_metrics, '\s*,\s*') AS em (metric_code)
INNER JOIN quality_signal AS qs
    ON qs.signal_code = sak.signal_id
INNER JOIN metric AS m
    ON m.metric_code = em.metric_code;

INSERT INTO signal_detection (
    quality_signal_id,
    metric_id,
    site_id,
    first_flag_month_date,
    first_action_month_date,
    months_to_flag,
    months_to_action,
    is_detected,
    latest_status
)
SELECT
    qs.id,
    m.id,
    si.id,
    ssd.first_flag_month::DATE,
    ssd.first_action_month::DATE,
    ssd.months_to_flag::INTEGER,
    ssd.months_to_action::INTEGER,
    ssd.detected = 'Y',
    ssd.latest_status
FROM staging.signal_detection AS ssd
INNER JOIN quality_signal AS qs
    ON qs.signal_code = ssd.signal_id
INNER JOIN metric AS m
    ON m.metric_code = ssd.metric_id
LEFT JOIN site AS si
    ON si.site_code = ssd.site_id;

-- -----------------------------------------------------------------------------------------------------
-- 3) Every staging row must have landed (an INNER JOIN silently drops rows whose code has no parent).
-- -----------------------------------------------------------------------------------------------------
DO $$
DECLARE
    check_row RECORD;
BEGIN
    FOR check_row IN
        SELECT 'subject' AS table_name, (SELECT COUNT(*) FROM staging.subjects) AS staged, (SELECT COUNT(*) FROM rbqm.subject) AS loaded
        UNION ALL SELECT 'visit', (SELECT COUNT(*) FROM staging.visits), (SELECT COUNT(*) FROM rbqm.visit)
        UNION ALL SELECT 'protocol_deviation', (SELECT COUNT(*) FROM staging.protocol_deviations), (SELECT COUNT(*) FROM rbqm.protocol_deviation)
        UNION ALL SELECT 'adverse_event', (SELECT COUNT(*) FROM staging.adverse_events), (SELECT COUNT(*) FROM rbqm.adverse_event)
        UNION ALL SELECT 'data_query', (SELECT COUNT(*) FROM staging.queries), (SELECT COUNT(*) FROM rbqm.data_query)
        UNION ALL SELECT 'site_enrollment_month', (SELECT COUNT(*) FROM staging.enrollment_tracking), (SELECT COUNT(*) FROM rbqm.site_enrollment_month)
        UNION ALL SELECT 'historical_qtl_month', (SELECT COUNT(*) FROM staging.historical_qtl_monthly), (SELECT COUNT(*) FROM rbqm.historical_qtl_month)
        UNION ALL SELECT 'qtl_result', (SELECT COUNT(*) FROM staging.qtl_monthly), (SELECT COUNT(*) FROM rbqm.qtl_result)
        UNION ALL SELECT 'kri_result', (SELECT COUNT(*) FROM staging.kri_site_monthly), (SELECT COUNT(*) FROM rbqm.kri_result)
        UNION ALL SELECT 'signal_detection', (SELECT COUNT(*) FROM staging.signal_detection), (SELECT COUNT(*) FROM rbqm.signal_detection)
    LOOP
        IF check_row.staged <> check_row.loaded THEN
            RAISE EXCEPTION 'Load check failed for %: % staged, % loaded', check_row.table_name, check_row.staged, check_row.loaded;
        END IF;
    END LOOP;
END
$$;

DROP SCHEMA staging CASCADE;

COMMIT;

ANALYZE;
