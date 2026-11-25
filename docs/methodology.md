# Methodology: study QTLs and site KRIs

How [RENAL-PD-301](study-design.md) is monitored. The statistics live in [`rbqm_stats.py`](../rbqm_stats.py) and the
metric definitions in `dim_metric` (see the [data dictionary](../data_dictionary.md)).

## Monitoring design

| Element            | How it is set up                                                                                                                                         |
| ------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Unit of analysis   | Monthly cohorts of screening outcomes, visits, subject-months and SAEs for the one study                                                                  |
| Study QTLs         | Screen failure, important-deviation, discontinuation, missing-endpoint and late-SAE rates. All flag when the rate is **high**.                            |
| Phase I baseline   | Months with enough data from 3 completed prior studies. A beta-binomial fit (m, φ, ρ) is frozen before the study starts (`qtl_baseline`).                 |
| QTL test           | Exact one-sided (upper) beta-binomial tail: Warning < 0.05, Action < 0.005, two Warnings in a row = Action (`rbqm_stats.status(direction="up")`)          |
| Limits             | Recomputed for each month's denominator, so they widen in months with few screens, visits or SAEs (`warning_limit_pct`, `action_limit_pct`)             |
| Trend              | Advisory EWMA, λ = 0.2 (`ewma_pct`, `ewma_limit2_pct`, `ewma_limit3_pct`)                                                                                 |
| Site KRI test      | Each site against the other sites: beta-binomial for proportions; Poisson, or negative binomial when over-dispersed, for rates; BH q-values across sites |
| Minimum data       | A minimum denominator per metric (`dim_metric.min_denominator`). Below it, a point is Insufficient.                                                       |
| Frozen definitions | Metric definitions are frozen in `dim_metric`. Changing a definition means a new baseline.                                                                |

## Study QTLs

Each QTL has a Monthly and a Cumulative series.

| ID       | Numerator / denominator                                                                         | Month by             | Min n | Baseline (seed 301)      |
| -------- | ----------------------------------------------------------------------------------------------- | -------------------- | ----- | ------------------------ |
| QTL-SFR  | Screen failures / screening outcomes                                                            | outcome date         | 20    | 32.6 %                   |
| QTL-IPD  | Completed visits with ≥ 1 important deviation / completed visits                                | visit date           | 50    | 2.5 %                    |
| QTL-DISC | Early discontinuations / subject-months on study                                                | discontinuation date | 100   | 1.26 % per subject-month |
| QTL-PEM  | Week 24 due without the primary endpoint (discontinued subjects count as missing) / Week 24 due | Week 24 target date  | 10    | 13.2 %                   |
| QTL-SAE  | SAEs reported > 24 h after awareness / SAEs                                                     | awareness date       | 5     | 12.4 %                   |

How a point is judged:

- Each point's tail probability is `P(X ≥ x)`, where `X ~ BetaBinomial(n, m·κ, (1−m)·κ)` and `κ = 1/ρ − 1`.
- The fit gives `ρ = (φ − 1)/(n̄ − 1)`. φ is Pearson's χ² / (k − 1) across the baseline months. The binomial is used when φ ≤ 1.

Rules:

- The "two Warnings in a row = Action" rule applies only to the **Monthly** series. Consecutive Cumulative points share most of their data.
- Months below the minimum n are **Insufficient**, never OK.

## Site KRIs

Each site is compared with the other sites, and the comparison is recomputed at every month end.

| ID     | KRI                                         | Window                | Model                                    | Risk side                 |
| ------ | ------------------------------------------- | --------------------- | ---------------------------------------- | ------------------------- |
| KRI-01 | Screen failure rate                         | trailing 6 months     | beta-binomial                            | high                      |
| KRI-02 | Protocol deviations per 100 visits          | cumulative            | Poisson / NB                             | high                      |
| KRI-03 | Important deviations per 100 visits         | cumulative            | Poisson / NB                             | high                      |
| KRI-04 | Discontinuations per 100 subject-months     | cumulative            | Poisson / NB                             | high                      |
| KRI-05 | SAEs reported > 24 h                        | cumulative            | beta-binomial                            | high                      |
| KRI-06 | AEs per 100 post-baseline visits            | cumulative            | Poisson / NB                             | **low** (under-reporting) |
| KRI-07 | Queries per 100 entered visits              | cumulative            | Poisson / NB                             | high                      |
| KRI-08 | Open queries older than 30 days             | snapshot at month end | beta-binomial                            | high                      |
| KRI-09 | Visits entered > 5 days after the visit     | trailing 3 months     | beta-binomial                            | high                      |
| KRI-10 | Missed or out-of-window visits              | cumulative            | beta-binomial                            | high                      |
| KRI-11 | Randomized vs plan                          | cumulative            | fixed thresholds: < 0.8 Amber, < 0.6 Red | low                       |
| KRI-12 | Subjects with an informed-consent deviation | cumulative            | beta-binomial                            | high                      |
| KRI-13 | Primary endpoint missing                    | cumulative            | beta-binomial                            | high                      |

How the site comparison works:

- **Leave-one-out.** The reference for a site is fitted on the *other* sites only, so a bad site cannot hide inside its own reference.
- **Proportions** use the beta-binomial fit (m, ρ) across the other sites.
- **Rates** take the pooled rate r of the other sites and the site's expected count μ = r × exposure. If the other sites are over-dispersed (Pearson φ > 1), the count is negative binomial with variance φ·μ; otherwise Poisson.
- **RAG:** Red when tail p < 0.005, Amber when p < 0.05, Green otherwise. Grey ("Insufficient") when the site's denominator is below the minimum.
- **BH q-values** are computed across the sites for each KRI and month. They show which flags survive multiplicity.
- **No two-in-a-row rule for site KRIs.** Cumulative snapshots are autocorrelated, so one Amber followed by another is not independent evidence.
- **Windows.** KRI-01 and KRI-09 use trailing windows because screening practice and data-entry backlogs change over time. A cumulative rate dilutes a new problem with the site's earlier, normal history: in testing, a cumulative KRI-01 never flagged signal S1.

`site_risk_summary` scores each site at the data cut as 3 × Red + Amber KRIs and ranks the sites.

Next: [Results](results.md) shows what this method caught in the study.
