"""One-shot scaffold for the production-like Power BI project.

Writes ``case_studies/production_like/pbip/`` (TMDL semantic model + PBIR report) over the PostgreSQL
``mart`` views. Running this again replaces the folder, including later edits made in Power BI Desktop.
``generate.py`` does not call this module. After the project has been edited in Desktop, the committed
TMDL and PBIR files are the source of truth.

The model imports ``mart`` as ``central_monitor``. No password is written. Parameters ``DbServer`` and
``DbName`` ship as ``localhost`` and ``rbqm``.
"""

from __future__ import annotations

import json
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pbip_writer as w

NAME = "sentrial_warehouse"
NAMESPACE = uuid.UUID("7c2a9e14-6b38-4f0d-8a77-1d5e4c9b0a62")
HERE = Path(__file__).resolve().parent
DB_SERVER = "localhost"
DB_NAME = "rbqm"
PARAMETERS = ("DbServer", "DbName")

S = "string"
I = "int64"
D = "double"
B = "boolean"
T = "date"

TABLES: dict[str, list[tuple[str, str, str]]] = {
    "country": [
        ("id", I, "Surrogate key."),
        ("country_code", S, "ISO country code."),
        ("country_name", S, "Country name."),
        ("region_name", S, "Region."),
    ],
    "site": [
        ("id", I, "Surrogate key."),
        ("site_code", S, "Business site code, such as 107."),
        ("site_label", S, "Site label used on the report."),
        ("country_id", I, "Country of the site."),
        ("investigator_code", S, "Investigator code."),
        ("site_type", S, "Site type."),
        ("activation_date", T, "Date the site was activated."),
        ("planned_randomized_count", I, "Planned number of randomized subjects."),
    ],
    "calendar_month": [
        ("id", I, "Surrogate key."),
        ("month_start_date", T, "First day of the month."),
        ("month_end_date", T, "Last day of the month."),
        ("month_label", S, "Display label, such as Oct 2026."),
        ("month_index", I, "Month number from the start of the study calendar."),
        ("is_latest", B, "True for the data-cut month."),
    ],
    "metric": [
        ("id", I, "Surrogate key."),
        ("metric_code", S, "Business metric code, such as KRI-01."),
        ("metric_level", S, "Study QTL or Site KRI."),
        ("metric_name", S, "Display name."),
        ("short_name", S, "Short name used in the metric label."),
        ("rbqm_category", S, "RBQM category."),
        ("numerator_definition", S, "What the numerator counts."),
        ("denominator_definition", S, "What the denominator counts."),
        ("unit", S, "Unit of the rate."),
        ("risk_direction", S, "Whether a higher rate is worse."),
        ("window_definition", S, "Time window."),
        ("method", S, "Statistical method."),
        ("min_denominator", I, "Smaller denominators are Insufficient."),
        ("warning_rule", S, "Warning rule."),
        ("action_rule", S, "Action rule."),
        ("method_rationale", S, "Why this method is used."),
    ],
    "subject": [
        ("id", I, "Surrogate key."),
        ("subject_code", S, "Business subject code."),
        ("site_id", I, "Site that screened the subject."),
        ("screening_calendar_month_id", I, "Calendar month of the screening date."),
        ("consent_date", T, "Date of consent."),
        ("icf_version", S, "Informed-consent version."),
        ("screening_date", T, "Screening date."),
        ("screening_outcome_date", T, "Date the screening outcome was known."),
        ("screening_outcome", S, "Randomized or Screen failure."),
        ("screen_fail_reason", S, "Reason for screen failure."),
        ("screen_fail_criterion", S, "Screen-failure criterion."),
        ("is_randomized", B, "True when the subject was randomized."),
        ("randomization_date", T, "Randomization date."),
        ("arm", S, "Treatment arm."),
        ("dialysis_modality", S, "Dialysis modality."),
        ("subject_status", S, "Subject status at the data cut."),
        ("discontinuation_date", T, "Discontinuation date."),
        ("discontinuation_reason", S, "Discontinuation reason."),
        ("completion_date", T, "Completion date."),
        ("funnel_stage", S, "Furthest stage reached."),
    ],
    "protocol_deviation": [
        ("id", I, "Surrogate key."),
        ("deviation_code", S, "Business deviation code."),
        ("site_id", I, "Site of the subject."),
        ("subject_id", I, "Subject."),
        ("visit_id", I, "Visit, when the deviation is visit-related."),
        ("deviation_date", T, "Date of the deviation."),
        ("category", S, "Deviation category."),
        ("description", S, "Deviation description."),
        ("is_important", B, "True for an important protocol deviation."),
        ("is_informed_consent", B, "True when the deviation concerns informed consent."),
        ("amendment_period", S, "Protocol period."),
    ],
    "site_enrollment_month": [
        ("id", I, "Surrogate key."),
        ("site_id", I, "Site."),
        ("calendar_month_id", I, "Month."),
        ("screened_count", I, "Subjects screened in the month."),
        ("randomized_count", I, "Subjects randomized in the month."),
        ("planned_randomized_cum", D, "Cumulative planned randomized subjects."),
        ("actual_randomized_cum", I, "Cumulative randomized subjects."),
        ("actual_vs_plan_ratio", D, "Actual cumulative divided by plan."),
    ],
    "qtl_baseline": [
        ("id", I, "Surrogate key."),
        ("study_id", I, "Study."),
        ("metric_id", I, "Study QTL."),
        ("point_count", I, "Historical months in the frozen baseline."),
        ("baseline_pct", D, "Frozen baseline rate, percent."),
        ("phi", D, "Over-dispersion."),
        ("phi_ci_low", D, "Lower confidence limit of phi."),
        ("phi_ci_high", D, "Upper confidence limit of phi."),
        ("p_overdispersion", D, "Over-dispersion p-value."),
        ("rho", D, "Intra-study correlation."),
        ("se_baseline_pct", D, "Standard error of the baseline percent."),
        ("drift_p", D, "Drift p-value across the historical studies."),
        ("baseline_note", S, "Note on the baseline."),
    ],
    "qtl_result": [
        ("id", I, "Surrogate key."),
        ("study_id", I, "Study."),
        ("metric_id", I, "Study QTL."),
        ("calendar_month_id", I, "Month."),
        ("is_latest", B, "True for the data-cut month."),
        ("series", S, "Monthly or Cumulative."),
        ("numerator_count", I, "Numerator."),
        ("denominator_count", I, "Denominator."),
        ("rate_pct", D, "Observed rate, percent."),
        ("baseline_pct", D, "Frozen baseline, percent."),
        ("ratio_to_baseline", D, "Observed rate divided by the baseline."),
        ("warning_limit_pct", D, "Warning limit, percent."),
        ("action_limit_pct", D, "Action limit, percent."),
        ("tail_p", D, "Exact tail probability."),
        ("status", S, "OK, Warning, Action, or Insufficient."),
        ("status_rule", S, "Rule that set the status."),
        ("status_score", I, "2 Action, 1 Warning, 0 OK, -1 Insufficient."),
        ("ewma_pct", D, "EWMA percent. Advisory."),
        ("ewma_limit2_pct", D, "EWMA 2-sigma limit, percent."),
        ("ewma_limit3_pct", D, "EWMA 3-sigma limit, percent."),
        ("is_ewma_signal", B, "True when the EWMA is past its limit."),
    ],
    "kri_result": [
        ("id", I, "Surrogate key."),
        ("site_id", I, "Site."),
        ("metric_id", I, "Site KRI."),
        ("calendar_month_id", I, "Month."),
        ("is_latest", B, "True for the data-cut month."),
        ("numerator_value", D, "Numerator."),
        ("denominator_value", D, "Denominator."),
        ("site_value", D, "Site rate or count."),
        ("reference_value", D, "Leave-one-out reference."),
        ("expected_value", D, "Expected value under the reference."),
        ("observed_to_expected", D, "Observed divided by expected."),
        ("z_score", D, "Standardized residual."),
        ("tail_p", D, "Tail probability."),
        ("q_value", D, "Benjamini-Hochberg q-value."),
        ("rag", S, "Red, Amber, Green, or Insufficient."),
        ("rag_score", I, "2 Red, 1 Amber, 0 Green, -1 Insufficient."),
    ],
    "site_risk_summary": [
        ("id", I, "Surrogate key."),
        ("site_id", I, "Site."),
        ("red_kri_count", I, "Red KRIs at the data cut."),
        ("amber_kri_count", I, "Amber KRIs at the data cut."),
        ("risk_score", I, "3 times Red plus Amber."),
        ("risk_rank", I, "Rank of the risk score."),
        ("overall_rag", S, "Overall site RAG."),
        ("top_metric_id", I, "KRI that contributes most to the score."),
    ],
    "risk_action": [
        ("id", I, "Surrogate key."),
        ("review_month", T, "Review month."),
        ("site_code", S, "Site code stored on the action. Blank for a study-wide action."),
        ("site_id", I, "Site resolved from site_code. Blank when the code is blank or unknown."),
        ("metric_code", S, "Metric code stored on the action."),
        ("metric_id", I, "Metric resolved from metric_code. Blank when the code is unknown."),
        ("finding", S, "What the review found."),
        ("decision", S, "No action, Monitor, Investigate, or CAPA."),
        ("owner_role", S, "Role that owns the action."),
        ("due_date", T, "Due date."),
        ("closed_date", T, "Date the action was closed. Blank while it is open."),
    ],
}

SORT_BY = {("calendar_month", "month_label"): "month_start_date"}
CALCULATED = {("metric", "metric_label"): 'metric[metric_code] & " " & metric[short_name]'}

RELATIONSHIPS = [
    ("site", "country_id", "country", "id"),
    ("subject", "site_id", "site", "id"),
    ("subject", "screening_calendar_month_id", "calendar_month", "id"),
    ("protocol_deviation", "site_id", "site", "id"),
    ("site_enrollment_month", "site_id", "site", "id"),
    ("site_enrollment_month", "calendar_month_id", "calendar_month", "id"),
    ("qtl_result", "metric_id", "metric", "id"),
    ("qtl_result", "calendar_month_id", "calendar_month", "id"),
    ("qtl_baseline", "metric_id", "metric", "id"),
    ("kri_result", "site_id", "site", "id"),
    ("kri_result", "metric_id", "metric", "id"),
    ("kri_result", "calendar_month_id", "calendar_month", "id"),
    ("site_risk_summary", "site_id", "site", "id"),
    ("site_risk_summary", "top_metric_id", "metric", "id"),
    ("risk_action", "site_id", "site", "id"),
    ("risk_action", "metric_id", "metric", "id"),
]

MEASURE_LIST = [
    w.Measure("Subjects Screened", "COUNTROWS(subject)", "#,0", "Enrollment"),
    w.Measure("Subjects Randomized",
              "CALCULATE(COUNTROWS(subject), subject[is_randomized] = TRUE())", "#,0", "Enrollment"),
    w.Measure("Screen Failure %",
              'DIVIDE(CALCULATE(COUNTROWS(subject), subject[screening_outcome] = "Screen failure"), '
              "COUNTROWS(subject))", "0.0%", "Enrollment",
              "Screen failures divided by all subjects. The warehouse has no Pending outcome."),
    w.Measure("Protocol Deviations", "COUNTROWS(protocol_deviation)", "#,0", "Conduct"),
    w.Measure("Important PDs",
              "CALCULATE(COUNTROWS(protocol_deviation), protocol_deviation[is_important] = TRUE())",
              "#,0", "Conduct"),
    w.Measure("QTLs at Action (latest)",
              'CALCULATE(DISTINCTCOUNT(qtl_result[metric_id]), qtl_result[is_latest] = TRUE(), '
              'qtl_result[status] = "Action")', "0", "QTL",
              "Study QTLs at Action in the data-cut month."),
    w.Measure("Red Site KRIs (latest)",
              'CALCULATE(COUNTROWS(kri_result), kri_result[is_latest] = TRUE(), kri_result[rag] = "Red")',
              "0", "KRI"),
    w.Measure("Red KRI Flags", 'CALCULATE(COUNTROWS(kri_result), kri_result[rag] = "Red")', "0", "KRI"),
    w.Measure("Amber KRI Flags", 'CALCULATE(COUNTROWS(kri_result), kri_result[rag] = "Amber")', "0", "KRI"),
    w.Measure("Sites at Red",
              'CALCULATE(COUNTROWS(site_risk_summary), site_risk_summary[overall_rag] = "Red")', "0", "KRI"),
    w.Measure("KRI Value", "MIN(kri_result[site_value])", "0.0", "KRI",
              "Site value of the KRI."),
    w.Measure("KRI RAG Colour",
              f'SWITCH(MAX(kri_result[rag_score]), 2, "{w.RED}", 1, "{w.AMBER}", 0, "{w.GREEN}", "{w.GREY}")',
              "", "KRI", "Background colour of the heatmap."),
    w.Measure("Open actions",
              "CALCULATE(COUNTROWS(risk_action), ISBLANK(risk_action[closed_date]))", "0", "Actions",
              "Risk actions whose closed date is blank."),
]

MONTH = w.col("calendar_month", "month_label")
SITE = w.col("site", "site_label")
COUNTRY = w.col("country", "country_name")
METRIC = w.col("metric", "metric_name")
METRIC_LABEL = w.col("metric", "metric_label")
STUDY_QTL = [w.filter_in("level", w.col("metric", "metric_level"), ["Study QTL"])]
SITE_KRI = [w.filter_in("level", w.col("metric", "metric_level"), ["Site KRI"])]
BANNER = "SYNTHETIC DATA - fictitious study RENAL-PD-301, data cut 31 Oct 2026"


def filter_eq(name: str, field: dict, literal: str) -> dict:
    """Categorical filter whose literal is written as-is, so a boolean can be true rather than text."""
    entity, _ = w.entity_property(field)
    alias = entity.lstrip("_")[:1].lower()
    ref = json.loads(json.dumps(field))
    kind = "Column" if "Column" in ref else "Measure"
    ref[kind]["Expression"] = {"SourceRef": {"Source": alias}}
    return {"name": name, "field": field, "type": "Categorical", "howCreated": "User",
            "filter": {"Version": 2, "From": [{"Name": alias, "Entity": entity, "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [ref],
                                                       "Values": [[{"Literal": {"Value": literal}}]]}}}]}}


def latest(table: str) -> list[dict]:
    return [filter_eq("latest", w.col(table, "is_latest"), "true")]


def _header(page_title: str) -> w.Visual:
    return w.textbox("title", (16, 8, 1248, 56), [page_title, BANNER])


def _top_filter() -> dict:
    sub = {"Version": 2, "From": [{"Name": "d", "Entity": "site", "Type": 0},
                                  {"Name": "s", "Entity": "site_risk_summary", "Type": 0}],
           "Select": [{"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "site_label"},
                       "Name": "field"}],
           "OrderBy": [{"Direction": 2, "Expression": {"Aggregation": {"Expression": {"Column": {
               "Expression": {"SourceRef": {"Source": "s"}}, "Property": "risk_score"}}, "Function": 0}}}],
           "Top": 12}
    return {"Version": 2, "From": [{"Name": "subquery", "Expression": {"Subquery": {"Query": sub}}, "Type": 2},
                                   {"Name": "d", "Entity": "site", "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d"}},
                                                                        "Property": "site_label"}}],
                                            "Table": {"SourceRef": {"Source": "subquery"}}}}}]}


def overview() -> w.Page:
    cards = [("Subjects Screened", "Screened"), ("Subjects Randomized", "Randomized"),
             ("Screen Failure %", "Screen failure %"), ("QTLs at Action (latest)", "Study QTLs at Action"),
             ("Red Site KRIs (latest)", "Red site KRIs (latest)"), ("Sites at Red", "Sites at Red"),
             ("Open actions", "Open actions")]
    visuals = [_header(f"{w.TAGLINE}  |  RBQM leadership overview")]
    width = (1248 - 6 * 8) / 7
    for i, (measure, caption) in enumerate(cards):
        visuals.append(w.card(f"card{i}", (16 + i * (width + 8), 72, width, 96), w.msr(measure), caption))
    visuals.append(w.table("qtl_latest", (16, 176, 760, 260), "Study QTLs at the data cut (vs frozen historical baseline)",
                           [METRIC, w.col("qtl_result", "series"), w.agg("qtl_result", "numerator_count"),
                            w.agg("qtl_result", "denominator_count"), w.agg("qtl_result", "rate_pct", 1),
                            w.agg("qtl_result", "baseline_pct", 1), w.agg("qtl_result", "action_limit_pct", 1),
                            w.col("qtl_result", "status")],
                           latest("qtl_result"),
                           names={2: "x", 3: "n", 4: "Rate %", 5: "Baseline %", 6: "Action limit %", 7: "Status"}))
    visuals.append(w.chart("risk", "clusteredBarChart", (784, 176, 480, 260), "Site risk score (3 x Red + Amber KRIs)",
                           {"Category": [w.proj(SITE)], "Y": [w.proj(w.agg("site_risk_summary", "risk_score"), "Risk score")]},
                           w.agg("site_risk_summary", "risk_score"), True,
                           [{"name": "top", "field": SITE, "type": "TopN", "filter": _top_filter()}], labels=True))
    visuals.append(w.chart("flags", "clusteredColumnChart", (16, 444, 1248, 268), "Site KRI flags per month",
                           {"Category": [w.proj(MONTH)], "Y": [w.proj(w.msr("Red KRI Flags")),
                                                               w.proj(w.msr("Amber KRI Flags"))]},
                           MONTH, False))
    return w.Page("overview", "Leadership overview", visuals)


def qtl_page() -> w.Page:
    q = "qtl_result"
    visuals = [
        _header("Study QTL control charts"),
        w.slicer("metric", (16, 72, 420, 64), METRIC, "Study QTL", True,
                 ["Visits with an important protocol deviation"], STUDY_QTL),
        w.slicer("series", (444, 72, 200, 64), w.col(q, "series"), "Series", True, ["Monthly"]),
        w.textbox("help", (652, 72, 612, 64), ["How to read", "Rate above the warning line = Warning; above the action "
                                               "line (or two Monthly warnings in a row) = Action. Limits widen when "
                                               "the month has few observations. EWMA is advisory."], "10pt"),
        w.chart("rate", "lineChart", (16, 144, 760, 300), "Observed rate vs baseline and limits (%)",
                {"Category": [w.proj(MONTH)], "Y": [w.proj(w.agg(q, "rate_pct", 1), "Observed %"),
                                                    w.proj(w.agg(q, "baseline_pct", 1), "Baseline %"),
                                                    w.proj(w.agg(q, "warning_limit_pct", 1), "Warning limit %"),
                                                    w.proj(w.agg(q, "action_limit_pct", 1), "Action limit %")]},
                MONTH, False),
        w.chart("ewma", "lineChart", (784, 144, 480, 300), "EWMA (Monthly series only, advisory)",
                {"Category": [w.proj(MONTH)], "Y": [w.proj(w.agg(q, "ewma_pct", 1), "EWMA %"),
                                                    w.proj(w.agg(q, "baseline_pct", 1), "Baseline %"),
                                                    w.proj(w.agg(q, "ewma_limit2_pct", 1), "2-sigma %"),
                                                    w.proj(w.agg(q, "ewma_limit3_pct", 1), "3-sigma %")]},
                MONTH, False),
        w.table("points", (16, 452, 760, 260), "Points",
                [MONTH, w.agg(q, "numerator_count"), w.agg(q, "denominator_count"), w.agg(q, "rate_pct", 1),
                 w.agg(q, "tail_p", 3), w.col(q, "status"), w.col(q, "status_rule")],
                sort_by=MONTH, names={1: "x", 2: "n", 3: "Rate %", 4: "Tail p", 5: "Status", 6: "Rule"}),
        w.table("baseline", (784, 452, 480, 260), "Frozen Phase I baseline (3 completed studies)",
                [METRIC, w.agg("qtl_baseline", "point_count"), w.agg("qtl_baseline", "baseline_pct", 1),
                 w.agg("qtl_baseline", "phi", 1), w.agg("qtl_baseline", "drift_p", 1)],
                names={1: "Months", 2: "Baseline %", 3: "Over-dispersion (phi)", 4: "Drift p"}),
    ]
    return w.Page("qtl", "QTL control charts", visuals)


def heatmap_page() -> w.Page:
    k = "kri_result"
    value = w.msr("KRI Value")
    matrix = w.Visual("heat", "pivotTable", (16, 144, 1248, 400),
                      {"Rows": [w.proj(SITE, active=True)], "Columns": [w.proj(METRIC_LABEL)], "Values": [w.proj(value)]},
                      {"values": [{"properties": {"backColor": {"solid": {"color": {"expr": w.msr("KRI RAG Colour")}}}},
                                   "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}],
                                                "metadata": w.query_ref(value)}}],
                       "subTotals": [{"properties": {"rowSubtotals": w.boolean(False), "columnSubtotals": w.boolean(False)}}],
                       "total": [{"properties": {"totals": w.boolean(False)}}],
                       "columnHeaders": [{"properties": {"wordWrap": w.boolean(True)}}]},
                      w.title("Site x KRI heatmap (value; colour = RAG vs the other sites)"), SITE_KRI,
                      [{"field": SITE, "direction": "Ascending"}])
    visuals = [
        _header("Site KRI heatmap"),
        w.slicer("month", (16, 72, 260, 64), MONTH, "Month", True, [w.LATEST_LABEL]),
        w.slicer("country", (284, 72, 260, 64), COUNTRY, "Country"),
        w.textbox("legend", (552, 72, 712, 64), ["Colour key", "Red: tail p < 0.005; Amber: tail p < 0.05 (vs the other "
                                                 "sites, leave-one-out); Green: no evidence; grey: too little data. "
                                                 "Cumulative to the month (KRI-01 last 6 months, KRI-08 snapshot, "
                                                 "KRI-09 last 3 months)."],
                  "10pt"),
        matrix,
        w.table("flags", (16, 552, 1248, 160), "Amber / Red site KRIs in the month",
                [SITE, METRIC, w.agg(k, "numerator_value"), w.agg(k, "denominator_value"), w.agg(k, "site_value", 1),
                 w.agg(k, "reference_value", 1), w.agg(k, "observed_to_expected", 1), w.agg(k, "tail_p", 3),
                 w.agg(k, "q_value", 3), w.col(k, "rag")],
                [w.filter_in("rag", w.col(k, "rag"), ["Red", "Amber"])] + SITE_KRI, w.agg(k, "tail_p", 3),
                names={2: "Numerator", 3: "Denominator", 4: "Site", 5: "Other sites", 6: "Obs / exp", 7: "Tail p",
                       8: "BH q", 9: "RAG"}),
    ]
    return w.Page("heatmap", "Site KRI heatmap", visuals)


def site_page() -> w.Page:
    k = "kri_result"
    visuals = [
        _header("Site drill-down"),
        w.slicer("site", (16, 72, 260, 64), SITE, "Site", True, ["Site 107"]),
        w.slicer("kri", (284, 72, 360, 64), METRIC_LABEL, "Site KRI", True, ["KRI-01 Screen fail"], SITE_KRI),
        w.textbox("help", (652, 72, 612, 64), ["Funnel", "Each dot is a site at the data cut: the KRI value against its "
                                               "denominator. Small sites scatter more; the site slicer does not filter "
                                               "the funnel."], "10pt"),
        w.chart("trend", "lineChart", (16, 144, 620, 290), "Site vs the other sites over time",
                {"Category": [w.proj(MONTH)], "Y": [w.proj(w.agg(k, "site_value", 1), "Site"),
                                                    w.proj(w.agg(k, "reference_value", 1), "Other sites")]},
                MONTH, False),
        w.Visual("funnel", "scatterChart", (644, 144, 620, 290),
                 {"Category": [w.proj(SITE)], "X": [w.proj(w.agg(k, "denominator_value"), "Denominator")],
                  "Y": [w.proj(w.agg(k, "site_value", 1), "Site value")]}, {},
                 w.title("Funnel at the data cut (all sites)"), latest(k)),
        w.table("kris", (16, 442, 760, 270), "All KRIs of the site at the data cut",
                [METRIC_LABEL, w.agg(k, "numerator_value"), w.agg(k, "denominator_value"), w.agg(k, "site_value", 1),
                 w.agg(k, "reference_value", 1), w.agg(k, "tail_p", 3), w.agg(k, "q_value", 3), w.col(k, "rag")],
                latest(k), METRIC_LABEL,
                names={1: "Numerator", 2: "Denominator", 3: "Site", 4: "Other sites", 5: "Tail p", 6: "BH q", 7: "RAG"}),
        w.table("pds", (784, 442, 480, 270), "Protocol deviations of the site",
                [w.col("protocol_deviation", "deviation_date"), w.col("protocol_deviation", "category"),
                 w.col("protocol_deviation", "description"), w.col("protocol_deviation", "is_important")],
                sort_by=w.col("protocol_deviation", "deviation_date"), descending=True),
    ]
    return w.Page("site", "Site drill-down", visuals, no_filter=[("site", "funnel"), ("kri", "kris")])


def enrollment_page() -> w.Page:
    e, s = "site_enrollment_month", "subject"
    visuals = [
        _header("Enrollment and screening"),
        w.slicer("country", (16, 72, 260, 64), COUNTRY, "Country"),
        w.slicer("site", (284, 72, 260, 64), SITE, "Site"),
        w.card("screened", (552, 72, 230, 64), w.msr("Subjects Screened"), "Screened"),
        w.card("randomized", (790, 72, 230, 64), w.msr("Subjects Randomized"), "Randomized"),
        w.card("sf", (1028, 72, 236, 64), w.msr("Screen Failure %"), "Screen failure %"),
        w.chart("plan", "lineChart", (16, 144, 760, 290), "Cumulative randomized vs plan",
                {"Category": [w.proj(MONTH)], "Y": [w.proj(w.agg(e, "actual_randomized_cum"), "Actual"),
                                                    w.proj(w.agg(e, "planned_randomized_cum"), "Plan")]},
                MONTH, False),
        w.chart("reasons", "clusteredBarChart", (784, 144, 480, 290), "Screen failure reasons",
                {"Category": [w.proj(w.col(s, "screen_fail_reason"))], "Y": [w.proj(w.agg(s, "id", 2), "Subjects")]},
                w.agg(s, "id", 2), True, [w.filter_in("sf", w.col(s, "screening_outcome"), ["Screen failure"])], True),
        w.chart("screening", "clusteredColumnChart", (16, 442, 760, 270), "Screening outcomes by month of screening",
                {"Category": [w.proj(MONTH)], "Series": [w.proj(w.col(s, "screening_outcome"))],
                 "Y": [w.proj(w.agg(s, "id", 2), "Subjects")]}, MONTH, False),
        w.chart("stage", "clusteredBarChart", (784, 442, 480, 270), "Subjects by furthest stage reached",
                {"Category": [w.proj(w.col(s, "funnel_stage"))], "Y": [w.proj(w.agg(s, "id", 2), "Subjects")]},
                w.agg(s, "id", 2), True, labels=True),
    ]
    return w.Page("enrollment", "Enrollment & screening", visuals)


def signals_page() -> w.Page:
    a = "risk_action"
    visuals = [
        _header("Risk actions and site KRI flags"),
        w.table("actions", (16, 72, 1248, 360), "Actions recorded at the monthly review",
                [w.col(a, "review_month"), w.col(a, "site_code"), w.col(a, "metric_code"), w.col(a, "finding"),
                 w.col(a, "decision"), w.col(a, "owner_role"), w.col(a, "due_date"), w.col(a, "closed_date")],
                sort_by=w.col(a, "review_month"), descending=True),
        w.chart("flags", "clusteredColumnChart", (16, 440, 1248, 272), "Site KRI flags per month (all sites)",
                {"Category": [w.proj(MONTH)], "Y": [w.proj(w.msr("Red KRI Flags")), w.proj(w.msr("Amber KRI Flags"))]},
                MONTH, False),
    ]
    return w.Page("signals", "Signals & actions", visuals)


def method_page() -> w.Page:
    m = "metric"
    text = [
        "Methodology: risk-based quality management with QTLs and KRIs",
        "Study QTLs: a Phase I baseline is fitted on 3 completed prior studies and frozen before the study starts; each month the observed count is judged by its exact beta-binomial tail. "
        "Over-dispersion (phi) widens the limits so month-to-month noise is not flagged.",
        "Warning: tail p < 0.05. Action: tail p < 0.005, or two Monthly warnings in a row. EWMA is advisory. "
        "Months with fewer observations than the minimum are Insufficient, not OK.",
        "Site KRIs compare each site with the other sites (leave-one-out): beta-binomial for proportions, Poisson "
        "or negative binomial for rates when the sites are over-dispersed. Amber p < 0.05, Red p < 0.005; BH q-values per "
        "KRI and month show how many flags chance alone explains. Cumulative KRIs are autocorrelated, so the "
        "two-in-a-row rule is not applied to them.",
        "Caveats: small denominators; 13 KRIs x 40 sites means about 1 in 20 Amber flags are expected by chance; "
        "all data are SYNTHETIC. The injected-signal answer key is not in this model.",
    ]
    visuals = [
        w.textbox("text", (16, 8, 1248, 250), text),
        w.table("metrics", (16, 266, 1248, 446), "Metric definitions",
                [w.col(m, "metric_code"), w.col(m, "metric_level"), w.col(m, "metric_name"),
                 w.col(m, "numerator_definition"), w.col(m, "denominator_definition"), w.col(m, "method"),
                 w.col(m, "warning_rule"), w.col(m, "action_rule"), w.col(m, "method_rationale")],
                sort_by=w.col(m, "metric_code")),
    ]
    return w.Page("method", "Methodology", visuals)


def pages() -> list[w.Page]:
    return [overview(), qtl_page(), heatmap_page(), site_page(), enrollment_page(), signals_page(), method_page()]


def _partition(view: str) -> list[str]:
    return [
        "let",
        "    Source = PostgreSQL.Database(DbServer, DbName, [HierarchicalNavigation=true]),",
        f'    Navigation = Source{{[Schema="mart", Item="{view}"]}}[Data]',
        "in",
        "    Navigation",
    ]


def table_tmdl(table: str) -> str:
    lines = [f"table {w.quote(table)}", f"\tlineageTag: {w.lineage('table', table)}", ""]
    for column, kind, description in TABLES[table]:
        lines += [f"\t/// {description}", f"\tcolumn {w.quote(column)}", f"\t\tdataType: {w.TMDL_TYPES.get(kind, kind)}"]
        if kind == "date":
            lines.append("\t\tformatString: yyyy-mm-dd")
        elif kind == "int64":
            lines.append("\t\tformatString: 0")
        lines += [f"\t\tlineageTag: {w.lineage('column', table, column)}", "\t\tsummarizeBy: none",
                  f"\t\tsourceColumn: {column}"]
        if (table, column) in SORT_BY:
            lines.append(f"\t\tsortByColumn: {SORT_BY[(table, column)]}")
        lines += ["", "\t\tannotation SummarizationSetBy = User", ""]
        if kind == "date":
            lines += ["\t\tannotation UnderlyingDateTimeDataType = Date", ""]
    for (owner, column), dax in CALCULATED.items():
        if owner == table:
            lines += [f"\tcolumn {w.quote(column)} = {dax}", f"\t\tlineageTag: {w.lineage('column', table, column)}",
                      "\t\tsummarizeBy: none", "", "\t\tannotation SummarizationSetBy = Automatic", ""]
    lines += [f"\tpartition {w.quote(table)} = m", "\t\tmode: import", "\t\tsource ="]
    lines += w._block(_partition(table), 4)
    lines += ["", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(lines)


def measures_tmdl() -> str:
    lines = [f"table {w.MEASURES}", f"\tlineageTag: {w.lineage('table', w.MEASURES)}", ""]
    for measure in MEASURE_LIST:
        if measure.description:
            lines.append(f"\t/// {measure.description}")
        lines.append(f"\tmeasure {w.quote(measure.name)} = {measure.expression}")
        if measure.fmt:
            lines.append(f"\t\tformatString: {measure.fmt}")
        if measure.folder:
            lines.append(f"\t\tdisplayFolder: {measure.folder}")
        lines += [f"\t\tlineageTag: {w.lineage('measure', measure.name)}", ""]
    lines += ["\tcolumn Column1", "\t\tdataType: string", "\t\tisHidden",
              f"\t\tlineageTag: {w.lineage('column', w.MEASURES, 'Column1')}",
              "\t\tsummarizeBy: none", "\t\tsourceColumn: Column1", "",
              "\t\tannotation SummarizationSetBy = Automatic", ""]
    lines += [f"\tpartition {w.MEASURES} = m", "\t\tmode: import", "\t\tsource ="]
    lines += w._block(["let", "    Source = #table(type table [Column1 = text], {})", "in", "    Source"], 4)
    lines += ["", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(lines)


def relationships_tmdl() -> str:
    lines = []
    for many, many_col, one, one_col in RELATIONSHIPS:
        lines += [f"relationship {w.lineage('relationship', many, many_col, one, one_col)}",
                  f"\tfromColumn: {w.quote(many)}.{w.quote(many_col)}",
                  f"\ttoColumn: {w.quote(one)}.{w.quote(one_col)}", ""]
    return "\n".join(lines)


def model_tmdl() -> str:
    tables = list(TABLES) + [w.MEASURES]
    order = json.dumps(list(PARAMETERS) + tables, separators=(",", ":"))
    lines = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-US", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull",
             "", f"annotation PBI_QueryOrder = {order}", "", "annotation __PBI_TimeIntelligenceEnabled = 0", "",
             'annotation PBI_ProTooling = ["DevMode"]', ""]
    lines += [f"ref table {w.quote(table)}" for table in tables]
    return "\n".join(lines) + "\n"


def expressions_tmdl() -> str:
    blocks = []
    for name, value in (("DbServer", DB_SERVER), ("DbName", DB_NAME)):
        blocks.append("\n".join([
            f"expression {name} = {w.m_string(value)} meta [IsParameterQuery=true, Type=\"Text\", "
            "IsParameterQueryRequired=true]",
            f"\tlineageTag: {w.lineage('expression', name)}",
            "",
            "\tannotation PBI_NavigationStepName = Navigation",
            "",
            "\tannotation PBI_ResultType = Text",
            "",
        ]))
    return "\n".join(blocks)


def platform(kind: str) -> dict:
    return {"$schema": w.SCHEMAS["platform"], "metadata": {"type": kind, "displayName": NAME},
            "config": {"version": "2.0", "logicalId": w.lineage("item", kind, NAME)}}


def model_columns() -> dict[str, set[str]]:
    columns = {table: {name for name, _, _ in spec} for table, spec in TABLES.items()}
    for (table, column) in CALCULATED:
        columns[table].add(column)
    columns[w.MEASURES] = set()
    return columns


def check_warehouse(out: Path) -> list[str]:
    problems = []
    columns = model_columns()
    measures = {measure.name for measure in MEASURE_LIST}
    for path in out.rglob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"{path.relative_to(out)} is not valid JSON ({exc})")
            continue
        if path.name == "visual.json":
            for kind, entity, prop in w.field_refs(data):
                ok = prop in columns.get(entity, set()) if kind == "Column" else entity == w.MEASURES and prop in measures
                if not ok:
                    problems.append(f"{path.parent.name} references unknown {kind} {entity}[{prop}]")
    for measure in MEASURE_LIST:
        for quoted, plain, column in w._DAX_COL.findall(re.sub(r'"[^"]*"', '""', measure.expression)):
            table = quoted or plain
            if column not in columns.get(table, set()):
                problems.append(f"measure [{measure.name}] references unknown {table}[{column}]")
    for many, many_col, one, one_col in RELATIONSHIPS:
        if many_col not in columns.get(many, set()) or one_col not in columns.get(one, set()):
            problems.append(f"relationship {many}.{many_col} -> {one}.{one_col} uses an unknown column")
    texts = [path.read_text(encoding="utf-8") for path in (out / f"{NAME}.SemanticModel").rglob("*.tmdl")]
    if any("password" in text.lower() for text in texts):
        problems.append("a TMDL file contains the word password")
    return problems


def write_warehouse(out: Path | None = None) -> dict[str, int]:
    """Write the warehouse project. Re-running replaces Desktop edits in this folder."""
    out = out or (HERE / "pbip")
    if out.exists() and any(out.iterdir()) and not (out / f"{NAME}.pbip").is_file():
        raise RuntimeError(f"{out} exists but is not a generated {NAME} folder; not overwriting")
    previous = w.NAMESPACE
    w.NAMESPACE = NAMESPACE
    w._WRITTEN.clear()
    try:
        w._json(out / f"{NAME}.pbip", {"$schema": w.SCHEMAS["pbip"], "version": "1.0",
                                       "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                                       "settings": {"enableAutoRecovery": True}})
        w._text(out / ".gitignore", "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
        semantic = out / f"{NAME}.SemanticModel"
        definition = semantic / "definition"
        w._json(semantic / ".platform", platform("SemanticModel"))
        w._json(semantic / "definition.pbism", {"$schema": w.SCHEMAS["pbism"], "version": "4.2", "settings": {}})
        w._text(definition / "database.tmdl", "database\n\tcompatibilityLevel: 1606\n\n")
        w._text(definition / "model.tmdl", model_tmdl())
        w._text(definition / "expressions.tmdl", expressions_tmdl())
        w._text(definition / "relationships.tmdl", relationships_tmdl())
        for table in TABLES:
            w._text(definition / "tables" / f"{table}.tmdl", table_tmdl(table))
        w._text(definition / "tables" / f"{w.MEASURES}.tmdl", measures_tmdl())

        report = out / f"{NAME}.Report"
        report_definition = report / "definition"
        w._json(report / ".platform", platform("Report"))
        w._json(report / "definition.pbir", {"$schema": w.SCHEMAS["pbir"], "version": "4.0",
                                             "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
        w._json(report_definition / "report.json", w.report_json())
        w._json(report_definition / "version.json", {"$schema": w.SCHEMAS["version"], "version": "2.0.0"})
        built = [page.build() for page in pages()]
        w._json(report_definition / "pages" / "pages.json",
                {"$schema": w.SCHEMAS["pages"], "pageOrder": [page["name"] for page, _ in built],
                 "activePageName": built[0][0]["name"]})
        n_visuals = 0
        for page, visuals in built:
            w._json(report_definition / "pages" / page["name"] / "page.json", page)
            for visual in visuals:
                w._json(report_definition / "pages" / page["name"] / "visuals" / visual["name"] / "visual.json", visual)
                n_visuals += 1
        theme = report / "StaticResources" / "SharedResources" / "BaseThemes" / f"{w.THEME}.json"
        w._text(theme, (w.HERE / "case_studies" / "shared" / "theme" / f"{w.THEME}.json").read_text(encoding="utf-8"))
        w._prune(out)
    finally:
        w.NAMESPACE = previous
    problems = check_warehouse(out)
    if problems:
        raise RuntimeError("warehouse PBIP check failed:\n" + "\n".join(problems))
    return {"tables": len(TABLES) + 1, "relationships": len(RELATIONSHIPS), "measures": len(MEASURE_LIST),
            "pages": 7, "visuals": n_visuals}


def main() -> int:
    print(json.dumps(write_warehouse(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
