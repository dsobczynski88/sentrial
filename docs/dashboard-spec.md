# Sentrial dashboard specification: RBQM QTL / KRI monitoring

*Sentrial: see the signal before the site visit.*

> **SYNTHETIC DATA.** All studies, sites, subjects and events are fictitious (see the [project README](../README.md)).

This spec describes the 7-page RBQM dashboard.
- The Power BI version is already built in `case_studies/example/pbip/sentrial.pbip`.
- The Spotfire section shows how to build the same dashboard in TIBCO/Cloud Spotfire from the CSVs in `data/`.

Column definitions are in the [data dictionary](../data_dictionary.md).

## Conventions (both tools)

| Item | Rule |
|---|---|
| Month | Every `month` column is the first day of the month (`YYYY-MM-01`). Display `dim_month[month_label]` (e.g. `Oct 2026`), sorted by `month`. |
| Latest | `is_latest = "Y"` marks the data-cut month (Oct 2026) in `qtl_monthly`, `kri_site_monthly` and `dim_month`. |
| Flags | `Y` / `N` text. Blank means not applicable, or unknown at the data cut. |
| RAG colours | Red `#D64550`, Amber `#F2B134`, Green `#7FBF7F`, Insufficient (grey) `#E6E6E6` |
| Scores | `kri_site_monthly[rag_score]`: 2 Red, 1 Amber, 0 Green, -1 Insufficient. `qtl_monthly[status_score]`: 2 Action, 1 Warning, 0 OK, -1 Insufficient. |
| QTL series | `qtl_monthly[series]` is `Monthly` or `Cumulative`. Always filter to one series: mixing them double-counts. |
| Metric level | `dim_metric[level]`: `Study QTL` (5) or `Site KRI` (13). |
| Banner | Put "SYNTHETIC DATA – demonstration only" on every page. |

## Pages

### 1. Leadership overview

| Visual | Data | Notes |
|---|---|---|
| 7 KPI cards | Screened, Randomized, Screen failure %, Study QTLs at Action (latest), Red site KRIs (latest), Sites at Red, Injected signals detected | See the measure definitions below. |
| Table: Study QTLs at the data cut | `qtl_monthly` filtered to `is_latest = "Y"`: metric, series, x, n, rate %, baseline %, action limit %, status | Colour the status cell by the status. |
| Bar: Site risk score | `site_risk_summary`: site, `risk_score` (3 × Red + Amber KRIs) | Top 12, descending. |
| Columns: Site KRI flags per month | `kri_site_monthly`: count of Red and of Amber by month | Stacked or clustered. |

### 2. QTL control charts

- Slicers: Study QTL (`dim_metric[metric_name]`, level = Study QTL; single select, default QTL-IPD) and Series (default Monthly).
- Line chart by month: `rate_pct` (observed), `baseline_pct`, `warning_limit_pct`, `action_limit_pct`.
  - Limits move from month to month because they depend on that month's n. Draw them as lines (or a step chart), not as constants.
- EWMA chart (Monthly series): `ewma_pct`, `baseline_pct`, `ewma_limit2_pct`, `ewma_limit3_pct`. It is advisory.
- Points table: month, x, n, rate %, tail p, status, status_rule.
- Baseline table (`qtl_baseline`): months (`points`), baseline %, phi, drift p.
- Optional: colour the observed-rate markers by `status`.

### 3. Site KRI heatmap

- Slicers: Month (single select, default `Oct 2026`) and Country.
- Matrix:
  - rows = site;
  - columns = `metric_id & " " & short_name`, filtered to level = Site KRI;
  - value = `site_value`;
  - **background colour from `rag_score`** (see Conventions).
- Table of Amber/Red cells in the month: site, KRI, numerator, denominator, site value, reference value (other sites), observed/expected, tail p, BH q, RAG. Sort by tail p.
- Legend text:
  - Red p < 0.005, Amber p < 0.05, against the other sites (leave-one-out); grey = too little data.
  - Windows: cumulative, except KRI-01 (last 6 months), KRI-08 (snapshot) and KRI-09 (last 3 months).

### 4. Site drill-down

- Slicers: Site (default Site 107) and Site KRI (default KRI-01).
- Line: `site_value` against `reference_value` by month, for the selected site and KRI.
- **Funnel plot (scatter):** one dot per site at the data cut, with x = denominator and y = site value for the selected KRI.
  - The site slicer must **not** filter this visual. In Power BI, use edit interactions; in Spotfire, ignore the filtering scheme.
  - Optional: highlight the selected site.
- Table of all KRIs of the site at the data cut: numerator, denominator, site, other sites, tail p, BH q, RAG. The KRI slicer must not filter it.
- Table of the site's protocol deviations: date, category, description, important (newest first).

### 5. Enrollment & screening

- Slicers: Country and Site. Cards: Screened, Randomized, Screen failure %.
- Line: `enrollment_tracking` `actual_randomized_cum` against `planned_randomized_cum`, by month.
- Bar: screen-failure reasons (`subjects[screen_fail_reason]`, where screening_outcome = Screen failure).
- Columns: screening outcomes by month of screening (series = `screening_outcome`).
- Bar: subjects by furthest stage reached (`funnel_stage`).

### 6. Signals & actions (answer key)

- Table: `signals_answer_key` (signal, name, scope, site, start month, effect size, expected metrics, story).
- Table: `signal_detection` (signal, metric, site, start month, first flag, months to flag, first action, months to action, latest status).
- Columns: Red and Amber site-KRI flags per month (all sites). These show the background level of chance flags.

### 7. Methodology

- Text: how the study QTLs and site KRIs work, and the rules (copy from [Monitoring design](article.md#monitoring-design)).
- Table: `dim_metric` (id, level, name, numerator, denominator, method, warning rule, action rule, method rationale).

## Power BI (built)

`case_studies/example/pbip/sentrial.pbip`: 19 tables, 22 single-direction relationships (facts → dimensions only) and 7 pages.

To open:
1. Open the file.
2. Set the `DataFolder` parameter to the absolute path of the `data` folder (it ships as the placeholder
   `C:\path\to\sentrial\data`).
3. Select Refresh.

The model:
- **Calculated column:** `dim_metric[metric_label] = dim_metric[metric_id] & " " & dim_metric[short_name]`.
- **Sorting:** `dim_month[month_label]` is sorted by `dim_month[month]`.
- **Measures** (all in the `_Measures` table):

```DAX
Subjects Screened      = COUNTROWS(subjects)
Subjects Randomized    = CALCULATE(COUNTROWS(subjects), subjects[randomized] = "Y")
Screen Failure %       = DIVIDE(CALCULATE(COUNTROWS(subjects), subjects[screening_outcome] = "Screen failure"),
                                CALCULATE(COUNTROWS(subjects), subjects[screening_outcome] <> "Pending"))
Protocol Deviations    = COUNTROWS(protocol_deviations)
Important PDs          = CALCULATE(COUNTROWS(protocol_deviations), protocol_deviations[important] = "Y")
Open Queries           = CALCULATE(COUNTROWS(queries), queries[query_status] = "Open")
QTLs at Action (latest)= CALCULATE(DISTINCTCOUNT(qtl_monthly[metric_id]), qtl_monthly[is_latest] = "Y",
                                   qtl_monthly[status] = "Action")
Red Site KRIs (latest) = CALCULATE(COUNTROWS(kri_site_monthly), kri_site_monthly[is_latest] = "Y",
                                   kri_site_monthly[rag] = "Red")
Red KRI Flags          = CALCULATE(COUNTROWS(kri_site_monthly), kri_site_monthly[rag] = "Red")
Amber KRI Flags        = CALCULATE(COUNTROWS(kri_site_monthly), kri_site_monthly[rag] = "Amber")
Sites at Red           = CALCULATE(COUNTROWS(site_risk_summary), site_risk_summary[overall_rag] = "Red")
KRI Value              = MIN(kri_site_monthly[site_value])
KRI RAG Colour         = SWITCH(MAX(kri_site_monthly[rag_score]), 2, "#D64550", 1, "#F2B134", 0, "#7FBF7F", "#E6E6E6")
Signals Detected       = CALCULATE(DISTINCTCOUNT(signal_detection[signal_id]), signal_detection[detected] = "Y")
```

The heatmap uses *Conditional formatting → Background colour → Format style: Field value → `KRI RAG Colour`* on `KRI Value`.

## Spotfire

### Data

1. *Files and data → Add data*: add each CSV in `data/` as its own data table. Keep the table names. Import settings:
   - `month`, `*_date` and `month_end` as **Date**;
   - `site_id` as **String** (so it matches `dim_site`);
   - counts as Integer, and rates, p and q as Real.
2. *Data → Data table properties → Relations*: add these relations so filters and markings propagate.

| From table | Column | To table | Column |
|---|---|---|---|
| kri_site_monthly, site_risk_summary, enrollment_tracking, subjects, protocol_deviations, queries, visits, adverse_events | site_id | dim_site | site_id |
| dim_site | country_code | dim_country | country_code |
| kri_site_monthly, qtl_monthly | metric_id | dim_metric | metric_id |
| kri_site_monthly, qtl_monthly, enrollment_tracking | month | dim_month | month |

3. For simpler visuals, add the lookup columns directly to the fact tables (*Data → Add columns*, join on the key, left outer):
   - `dim_metric.short_name`, `level` and `metric_name` into `kri_site_monthly` and `qtl_monthly`;
   - `dim_site.site_label` and `country_code` into `kri_site_monthly`, `site_risk_summary` and `enrollment_tracking`.
4. Calculated columns:

```text
kri_site_monthly.[KRI]          Concatenate([metric_id], " ", [short_name])
kri_site_monthly.[Latest]       [is_latest] = "Y"
qtl_monthly.[Latest]            [is_latest] = "Y"
subjects.[Screen failed]        If([screening_outcome] = "Screen failure", 1, 0)
subjects.[Screen evaluable]     If([screening_outcome] != "Pending", 1, 0)
```

5. Document properties (*Edit → Document properties*):
   - `QTL` (String, default `QTL-IPD`), `Series` (default `Monthly`), `Site` (default `107`), `KRI` (default `KRI-01`);
   - `CutMonth` (Date, default `2026-10-01`).
   - Expose them on the pages with Text-area drop-down property controls. The values come from the `metric_id`, `series` and `site_id` columns.

### Colour scheme (save as `RAG`)

| Colouring | Rules |
|---|---|
| `rag` (Categorical) | Red → `#D64550`; Amber → `#F2B134`; Green → `#7FBF7F`; Insufficient → `#E6E6E6` |
| `Max([rag_score])` (Continuous, fixed values) | -1 → `#E6E6E6`, 0 → `#7FBF7F`, 1 → `#F2B134`, 2 → `#D64550`. Use *Segments* or *Fixed* gradient points, not *Gradient*. |
| `status` (Categorical) | Action → `#D64550`; Warning → `#F2B134`; OK → `#7FBF7F`; Insufficient → `#E6E6E6` |

### Visuals and expressions

| Page | Visual | Settings |
|---|---|---|
| Overview | KPI chart | `Count([subject_id])`; `Sum(If([randomized] = "Y", 1, 0))`; `Sum([Screen failed]) / Sum([Screen evaluable])` (format %). For latest QTLs at Action, limit by `[Latest] and [status] = "Action"` and use `UniqueCount([metric_id])`. For Red KRIs (latest), limit by `[Latest] and [rag] = "Red"` and use `Count()`. |
| Overview | Bar chart (site_risk_summary) | Y `Sum([risk_score])`, category `[site_label]`, sorted descending, *Show top 12*. |
| Overview / Signals | Bar chart (kri_site_monthly) | X `[month]` (binned Year.Month), Y `Count()`, colour by `[rag]`. Limit data using the expression `[rag] in ("Red", "Amber")`. |
| QTL | Line chart (qtl_monthly) | Limit by `[metric_id] = "${QTL}" and [series] = "${Series}"`. X `[month]`. Y: `Avg([rate_pct]) as [Observed %], Avg([baseline_pct]) as [Baseline %], Avg([warning_limit_pct]) as [Warning %], Avg([action_limit_pct]) as [Action %]`. Line by *(Column names)*. Optionally add a marker layer coloured by `[status]`. |
| QTL | Line chart (EWMA) | Same limit, with `[series] = "Monthly"`. Y: `Avg([ewma_pct]), Avg([baseline_pct]), Avg([ewma_limit2_pct]), Avg([ewma_limit3_pct])`. |
| QTL | Table | Columns month, x, n, rate_pct, tail_p, status, status_rule. Colour `status` by the `status` scheme. |
| Heatmap | Heat map (kri_site_monthly) | Limit by `[month] = Date("${CutMonth}")` (or a filter) and `[level] = "Site KRI"`. Y `[site_label]`, X `[KRI]`. Cell value `Max([rag_score])` with the RAG colour scheme. Tooltip: `Min([site_value])`, `Min([reference_value])`, `Min([tail_p])`, `Min([q_value])`, `Min([numerator])`, `Min([denominator])`. A Spotfire heat map colours by its cell value, so the displayed value is the score; see the next row for showing values. |
| Heatmap (alternative) | Cross table | Rows `[site_label]`, columns `[KRI]`, cell `Min([site_value])`. Cell colouring cannot read another column, so pair it with the heat map above, or colour by `Min([observed_to_expected])` (≥ 1.5 amber, ≥ 2 red) as an approximation. |
| Heatmap | Table | Limit by `[month] = Date("${CutMonth}") and [rag] in ("Red", "Amber")`. Sort by `tail_p` ascending. |
| Site | Line chart | Limit by `[site_id] = "${Site}" and [metric_id] = "${KRI}"`. Y `Avg([site_value]) as [Site], Avg([reference_value]) as [Other sites]`. |
| Site | Scatter plot (funnel) | Limit by `[metric_id] = "${KRI}" and [Latest]`, and *ignore filtering* (Data → Filtered rows: none). X `Sum([denominator])`, Y `Avg([site_value])`, marker by `[site_label]`. Colour by `[rag]`, plus a rule: `[site_id] = "${Site}"` → a heavy outline / black. |
| Site | Table (kri_site_monthly) | Limit by `[site_id] = "${Site}" and [Latest]`. |
| Site | Table (protocol_deviations) | Limit by `[site_id] = "${Site}"`. Sort by `pd_date` descending. |
| Enrollment | Line chart (enrollment_tracking) | Y `Sum([actual_randomized_cum]) as [Actual], Sum([planned_randomized_cum]) as [Plan]`, X `[month]`. Use Sum so it adds up across the filtered sites. |
| Enrollment | Bar charts (subjects) | `Count([subject_id])` by `[screen_fail_reason]` (limit `[screening_outcome] = "Screen failure"`); by `[funnel_stage]`; and by `[screening_month]` coloured by `[screening_outcome]`. |
| Signals | Tables | `signals_answer_key` and `signal_detection` as is. |

### Running the same method on your own data

1. Compute monthly x / n per QTL and per site × KRI (the shapes of `qtl_monthly` and `kri_site_monthly`). Then run `rbqm_stats.status()` and `site_proportion()` / `site_rate()` from Python, or a Spotfire *Data function* (TERR / Python).
2. Do not use simple fixed thresholds instead of these tests:
   - The beta-binomial and negative-binomial tails are what keep flags near 1 in 20 when n is small or sites truly differ.
   - The leave-one-out reference stops a bad site from hiding inside its own reference.
