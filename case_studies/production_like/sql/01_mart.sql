-- =====================================================================================================
-- Mart for the production-like Power BI project (SYNTHETIC DATA ONLY).
--
-- Run as rbqm_owner after the warehouse is loaded and the roles from the production-like README exist:
--   psql -U rbqm_owner -d rbqm -f case_studies/production_like/sql/01_mart.sql
--
-- Safe to rerun. Dropping schema mart rebuilds the views and does not touch schema ops, so rows in
-- ops.risk_action survive a warehouse reload. After 01_schema.sql drops schema rbqm, run this file
-- again to recreate the views and reapply the grants.
-- =====================================================================================================

DROP SCHEMA IF EXISTS mart CASCADE;
CREATE SCHEMA mart AUTHORIZATION rbqm_owner;

CREATE SCHEMA IF NOT EXISTS ops AUTHORIZATION rbqm_owner;

CREATE TABLE IF NOT EXISTS ops.risk_action (
    id             INTEGER GENERATED ALWAYS AS IDENTITY,
    review_month   DATE        NOT NULL,
    site_code      VARCHAR(10),
    metric_code    VARCHAR(10) NOT NULL,
    finding        TEXT        NOT NULL,
    decision       VARCHAR(20) NOT NULL,
    owner_role     VARCHAR(30) NOT NULL,
    due_date       DATE,
    closed_date    DATE,
    CONSTRAINT pk_risk_action PRIMARY KEY (id),
    CONSTRAINT cc_risk_action_decision CHECK (decision IN ('No action', 'Monitor', 'Investigate', 'CAPA'))
);

-- -----------------------------------------------------------------------------------------------------
-- Dimensions. Relationship keys are the surrogate ids.
-- -----------------------------------------------------------------------------------------------------

CREATE VIEW mart.country AS
SELECT id, country_code, country_name, region_name
FROM rbqm.country;

CREATE VIEW mart.site AS
SELECT id, site_code, site_label, country_id, investigator_code, site_type,
       activation_date, planned_randomized_count
FROM rbqm.site;

CREATE VIEW mart.calendar_month AS
SELECT id, month_start_date, month_end_date, month_label, month_index, is_latest
FROM rbqm.calendar_month;

CREATE VIEW mart.metric AS
SELECT id, metric_code, metric_level, metric_name, short_name, rbqm_category,
       numerator_definition, denominator_definition, unit, risk_direction, window_definition,
       method, min_denominator, warning_rule, action_rule, method_rationale
FROM rbqm.metric;

-- -----------------------------------------------------------------------------------------------------
-- Facts. Listing rows carry site_id so the model stays a star. is_latest is copied onto the QTL and
-- KRI facts from the calendar, because the page filters read it there.
-- -----------------------------------------------------------------------------------------------------

CREATE VIEW mart.subject AS
SELECT sub.id,
       sub.subject_code,
       sub.site_id,
       cm.id AS screening_calendar_month_id,
       sub.consent_date,
       sub.icf_version,
       sub.screening_date,
       sub.screening_outcome_date,
       sub.screening_outcome,
       sub.screen_fail_reason,
       sub.screen_fail_criterion,
       sub.is_randomized,
       sub.randomization_date,
       sub.arm,
       sub.dialysis_modality,
       sub.subject_status,
       sub.discontinuation_date,
       sub.discontinuation_reason,
       sub.completion_date,
       sub.funnel_stage
FROM rbqm.subject AS sub
LEFT JOIN rbqm.calendar_month AS cm
    ON cm.month_start_date = date_trunc('month', sub.screening_date::timestamp)::date;

CREATE VIEW mart.protocol_deviation AS
SELECT pd.id,
       pd.deviation_code,
       sub.site_id,
       pd.subject_id,
       pd.visit_id,
       pd.deviation_date,
       pd.category,
       pd.description,
       pd.is_important,
       pd.is_informed_consent,
       pd.amendment_period
FROM rbqm.protocol_deviation AS pd
JOIN rbqm.subject AS sub ON sub.id = pd.subject_id;

CREATE VIEW mart.site_enrollment_month AS
SELECT id, site_id, calendar_month_id, screened_count, randomized_count,
       planned_randomized_cum, actual_randomized_cum, actual_vs_plan_ratio
FROM rbqm.site_enrollment_month;

CREATE VIEW mart.qtl_baseline AS
SELECT id, study_id, metric_id, point_count, baseline_pct, phi, phi_ci_low, phi_ci_high,
       p_overdispersion, rho, se_baseline_pct, drift_p, baseline_note
FROM rbqm.qtl_baseline;

CREATE VIEW mart.qtl_result AS
SELECT q.id,
       q.study_id,
       q.metric_id,
       q.calendar_month_id,
       cm.is_latest,
       q.series,
       q.numerator_count,
       q.denominator_count,
       q.rate_pct,
       q.baseline_pct,
       q.ratio_to_baseline,
       q.warning_limit_pct,
       q.action_limit_pct,
       q.tail_p,
       q.status,
       q.status_rule,
       q.status_score,
       q.ewma_pct,
       q.ewma_limit2_pct,
       q.ewma_limit3_pct,
       q.is_ewma_signal
FROM rbqm.qtl_result AS q
JOIN rbqm.calendar_month AS cm ON cm.id = q.calendar_month_id;

CREATE VIEW mart.kri_result AS
SELECT k.id,
       k.site_id,
       k.metric_id,
       k.calendar_month_id,
       cm.is_latest,
       k.numerator_value,
       k.denominator_value,
       k.site_value,
       k.reference_value,
       k.expected_value,
       k.observed_to_expected,
       k.z_score,
       k.tail_p,
       k.q_value,
       k.rag,
       k.rag_score
FROM rbqm.kri_result AS k
JOIN rbqm.calendar_month AS cm ON cm.id = k.calendar_month_id;

CREATE VIEW mart.site_risk_summary AS
SELECT id, site_id, red_kri_count, amber_kri_count, risk_score, risk_rank, overall_rag, top_metric_id
FROM rbqm.site_risk_summary;

-- Codes on the action log stay as stored. The ids are resolved at read time and are null when a code
-- does not match a current site or metric (a study-wide action has a null site_code).
CREATE VIEW mart.risk_action AS
SELECT a.id,
       a.review_month,
       a.site_code,
       s.id AS site_id,
       a.metric_code,
       m.id AS metric_id,
       a.finding,
       a.decision,
       a.owner_role,
       a.due_date,
       a.closed_date
FROM ops.risk_action AS a
LEFT JOIN rbqm.site AS s ON s.site_code = a.site_code
LEFT JOIN rbqm.metric AS m ON m.metric_code = a.metric_code;

-- -----------------------------------------------------------------------------------------------------
-- Grants. central_monitor is a member of rbqm_reader, so it inherits SELECT on rbqm and mart.
-- INSERT and UPDATE on the action log are granted to the login directly. Views are owned by
-- rbqm_owner and are read with the owner's rights.
-- -----------------------------------------------------------------------------------------------------

GRANT USAGE ON SCHEMA rbqm TO rbqm_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA rbqm TO rbqm_reader;

GRANT USAGE ON SCHEMA mart TO rbqm_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA mart TO rbqm_reader;

GRANT USAGE ON SCHEMA ops TO central_monitor;
GRANT SELECT, INSERT, UPDATE ON ops.risk_action TO central_monitor;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ops TO central_monitor;
