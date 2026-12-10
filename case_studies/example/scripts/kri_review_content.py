"""Narrative blocks for the KRI follow-through case study and the limits and power guide.

Filled in by build_kri_case_study.py with numbers computed from data/ and rbqm_stats.py.
"""

from __future__ import annotations

from qtl_review_content import (  # noqa: F401  (re-exported for the builder)
    APPENDIX_END,
    APPENDIX_START,
    KRI_END,
    KRI_START,
    SKELETON,
    md_table,
    region_body,
    splice,
)

INTRO = """## Follow one site KRI through time

This walk-through expands [example Steps 4 and 5](README.md#step-4-follow-one-site-kri-through-time-20-min) and ends with the
*Check your understanding* questions. It continues the [QTL follow-through](#follow-one-qtl-through-time) (Step 3).
**Time:** about 40 minutes. **Source data:** `data/kri_site_monthly.csv`, `data/subjects.csv`,
`data/signals_answer_key.csv` and `data/signal_detection.csv`.

Rebuild this file (and the figures) from the repo root:

```powershell
uv run --with numpy --with scipy --with pandas --with matplotlib python case_studies/example/scripts/build_kri_case_study.py
```
"""


def section_context(story: str, mechanism: str, effect: str, start_month: str, first_flag: str, first_action: str,
                    months_to_flag: int, months_to_action: int) -> str:
    return f"""## Clinical context: Signal S1 (KRI-01, site 107)

A new sub-investigator at site **107** misreads the eGFR inclusion range from **{start_month}**, so eligible subjects
are screen-failed on criterion I3. The planted signal is **S1** in the answer key.

| Field | Value |
| --- | --- |
| Story | {story} |
| Mechanism | {mechanism} |
| Effect | {effect} |
| First flag (Amber) | {first_flag} (`months_to_flag` = {months_to_flag}) |
| First Red | {first_action} (`months_to_action` = {months_to_action}) |

**KRI-01** is the screen-failure rate over the **trailing 6 months**: screen failures with an outcome date in the
window divided by screening outcomes (randomized + screen failure) in the window. Site 107 is compared with the
*other* sites (leave-one-out), using an exact one-sided beta-binomial upper tail. Amber is `tail_p < 0.05`, Red is
`tail_p < 0.005`, and a site with fewer than **{{min_n}}** outcomes in the window is Insufficient.
""".replace("{min_n}", "10")


def section_step4(bullets: str, table_md: str, q_note: str) -> str:
    return f"""## Step 4. Follow KRI-01 for site 107

Filter `data/kri_site_monthly.csv` to `site_id = 107` and `metric_id = KRI-01`.

{bullets}

### Results from Sep 2025 (the month the problem starts)

{table_md}

### Charts

![KRI-01 site 107 rate vs the other sites](figures/kri01_site_vs_reference.png)

![KRI-01 site 107 tail p and q-value](figures/kri01_tail_p.png)

### What tail_p and q_value say

- `tail_p` asks "if site 107 behaved like the other sites, how often would we see this many screen failures or more
  out of this many outcomes?" It is one test for one site.
- `q_value` is the Benjamini-Hochberg adjusted p-value across the sites that were *tested* in that month (sites
  below the minimum denominator are Insufficient and are not counted, so this is fewer than 40). It asks "would
  this still look unusual after accounting for testing so many sites?" The scatter below shows every site tested in
  the month of the first Red. {q_note}

![tail_p vs q_value across sites in the first Red month](figures/kri01_p_vs_q.png)

Amber months usually have a `q_value` far above 0.05. That is why an Amber flag is a prompt to look, while a Red
whose `q_value` is also small is much harder to dismiss.
"""


def section_kri06(summary: str, chart: str) -> str:
    return f"""### The low-side contrast: KRI-06, site 204

Signal **S3**: site 204 records only the AEs that lead to a hospital visit, so its adverse-event rate is about 70 %
lower than the other sites. KRI-06 has `direction = down`, so it uses the **lower** tail `P(X ≤ x)`. Here low values
are the risk (possible under-reporting) and high values are not flagged.

{summary}

{chart}
"""


def section_hand_calc(h: dict) -> str:
    return f"""## How the Red in {h['month']} is calculated by hand

This reproduces `tail_p` for site {h['site']}, {h['month']}, KRI-01 (`{h['csv_tail']}` in the CSV) using only
`data/subjects.csv` and the other sites' numerators and denominators.

### 1. Get x and n for the site

n is the number of screening outcomes in the **trailing 6 months** (this month and the five before it):
{h['window_start']} to {h['window_end']}. Keep subjects at site {h['site']} whose `screening_outcome` is *Randomized* or
*Screen failure* and whose `screening_outcome_date` falls in the window (Pending subjects do not count; it is the
outcome date, not `screening_date`).

{h['window_table']}

So **x = {h['x']}** screen failures and **n = {h['n']}** outcomes, a site rate of {h['x']}/{h['n']} = {h['rate']:.1f} %.
This matches `numerator` and `denominator` in `kri_site_monthly.csv`.

### 2. Build the reference from the other sites

Do the same count for every other site with the same window. Keep only sites with **n ≥ {h['min_n']}** (the
`min_denominator` for KRI-01). That leaves **{h['k']} sites** with {h['sum_x']} failures out of {h['sum_n']} outcomes.

**Pooled rate:** m = {h['sum_x']} / {h['sum_n']} = **{h['m']:.4f}** (`reference_value` = {h['ref_pct']:.1f} %).

### 3. Over-dispersion (Pearson)

For the {h['k']} reference sites, with xᵢ failures out of nᵢ outcomes:

χ² = Σ (xᵢ − nᵢ·m)² / (nᵢ·m·(1 − m)) = **{h['chi2']:.3f}**, with k − 1 = {h['df']} degrees of freedom.

φ = χ² / (k − 1) = **{h['phi']:.4f}**. A value above 1 means the sites differ more than coin-flip randomness.

### 4. Intra-site correlation and beta parameters

n̄ is the mean denominator of the reference sites: {h['sum_n']} / {h['k']} = **{h['n_bar']:.2f}**.

ρ = (φ − 1) / (n̄ − 1) = ({h['phi']:.4f} − 1) / ({h['n_bar']:.2f} − 1) = **{h['rho']:.5f}**

κ = 1/ρ − 1 = **{h['kappa']:.2f}**, α = m·κ = **{h['alpha']:.2f}**, β = (1 − m)·κ = **{h['beta']:.2f}**

If φ ≤ 1 then ρ = 0 and the test is a plain binomial.

### 5. Add up the upper tail

For a beta-binomial with n = {h['n']}:

P(X = j) = C(n, j) · B(j + α, n − j + β) / B(α, β), where B is the beta function.

`tail_p` = P(X ≥ x) = sum of P(X = j) for j = {h['x']} … {h['n']}:

{h['pmf_table']}

That is **{h['tail']:.6f}**, which matches the CSV (`{h['csv_tail']}`). It is below 0.005, so the flag is **Red**.
For comparison, a plain binomial with the same m gives {h['binom_tail']:.6f}, and the z-score reported in the CSV is
{h['z']:.2f}: the normal approximation would understate how heavy the tail is at n = {h['n']}.

You can write each pmf term in log form with `scipy.special.betaln`, or use the recurrence
P(X = j+1) / P(X = j) = (n − j)(j + α) / ((j + 1)(n − j − 1 + β)).

### 6. Multiplicity (Benjamini-Hochberg)

In {h['month']}, {h['n_tested']} sites were tested on KRI-01. Site {h['site']} has the smallest p-value (rank {h['rank']}).
BH gives p × k / rank = {h['p']:.6f} × {h['n_tested']} / {h['rank']} = {h['bh_raw']:.4f}, and takes the minimum over
all ranks at or above it, so **q = {h['q']:.4f}** (CSV `{h['csv_q']}`). Still below 0.05, so the Red survives the
correction for testing {h['n_tested']} sites.
"""


def section_step5(month: str, month_table: str, flags_table: str, n_flags: int, n_eval: int, expected: float,
                  n_planted: int, n_q_sig: int, overall_table: str, overall_text: str, n_stat_eval: int,
                  n_stat_flags: int) -> str:
    return f"""## Step 5. Look at the false alarms

Filter `kri_site_monthly.csv` to `rag = Amber` or `rag = Red` for a single month. We use **{month}**, the latest month.

### One month ({month})

{month_table}

Of {n_eval} evaluable site-KRI points in that month, **{n_flags}** are Amber or Red. Only **{n_planted}** of the flags
belong to a planted signal, and only **{n_q_sig}** have `q_value < 0.05`. KRI-11 is a fixed-threshold KRI with no
`tail_p`, so set it aside: of the {n_stat_eval} statistical points, {n_stat_flags} flag. A perfectly calibrated test would
flag about {expected:.0f} (5 %) by chance. The project's "about 26 a month" figure is 13 KRIs × 40 sites × 5 % and assumes
every point is evaluable. Here fewer flag than that, because many points are Insufficient and exact tests on
small counts are conservative. The flags that are *not* planted are the false alarms.

{flags_table}

### All months

{overall_table}

{overall_text}

![Amber and Red flags per KRI over all months](figures/kri_flags_by_kri.png)

Read [False alarms](../../docs/article.md#false-alarms) in the results. The lesson is that KRIs are a **screening
tool**: with 13 KRIs and 40 sites you expect flags by chance, KRI-11 flags against a fixed operational target
rather than a statistical test, and people decide what is real. Use `q_value`, persistence across months and
agreement between related KRIs to decide where to look first.
"""


CHECK_QUESTIONS = """## Check your understanding

Try each question first, then open the answer.

**1. Why is a study-wide problem (S2) caught by a QTL but barely by the site KRIs?**

<details><summary>Answer</summary>

A site KRI compares each site with the *other sites in the same study*. When amendment 2 raises important
deviations at every site, the reference rises with them, so no site looks unusual. A QTL compares the study with a
baseline frozen from three earlier studies, so a shift everywhere moves it away from that baseline.
</details>

**2. Why does KRI-01 use a trailing 6-month window instead of a cumulative one?**

<details><summary>Answer</summary>

A cumulative rate keeps all the normal early months, so a new problem enters slowly. After a fix it would also
stay high for a long time. The trailing window lets the problem enter within months and leave again after a
CAPA: site 107 goes Amber in Feb 2026 and Red in Mar 2026, then returns to Green from Jul 2026 once the failing
months drop out of the window. It also reaches the minimum n of 10 faster than a single month would, because a
site has only a few outcomes per month.
</details>

**3. Why does the two-Warnings-in-a-row rule apply only to the Monthly QTL series?**

<details><summary>Answer</summary>

Consecutive Monthly points use different data, so two Warnings in a row are two separate pieces of evidence.
Consecutive Cumulative points share most of their data (the later one contains the earlier one), so a second
Warning is not independent confirmation. See [Methodology](../../docs/article.md#study-qtls).
</details>

**4. A site is Amber on one KRI this month. What should the study team do?**

<details><summary>Answer</summary>

Treat it as a prompt to look, not a finding. Check the data for entry errors or late data, look at `q_value` and
at whether the flag persisted from earlier months, check related KRIs at the same site, and read the underlying
records. Escalate or start a CAPA only if the review confirms a real problem. One Amber flag in 13 KRIs × 40 sites
is expected by chance (Step 5).
</details>

**5. Why is a site with 9 screening outcomes Insufficient on KRI-01, and does reaching 10 mean the test is
well powered?**

<details><summary>Answer</summary>

The minimum denominator (`dim_metric.min_denominator`, 10 for KRI-01) is a data-sufficiency floor. Below it no
rate is computed, so the status is Insufficient and never OK. It is not derived from a power calculation: at
n = 10 the site needs 7 of 10 screen failures (70 %) for Amber and 8 of 10 for Red against a reference of about
31 %. See [Limits and power](#limits-and-power).
</details>

**6. In Mar 2026 site 107 has `tail_p` = 0.0005 and `q_value` = 0.0095. In Feb 2026 it has `tail_p` = 0.019 and
`q_value` = 0.18. How do you read the two months?**

<details><summary>Answer</summary>

Both are flagged by the per-site p-value rules (Red and Amber). After correcting for the number of sites tested,
only March still looks unusual (q < 0.05). February is a reasonable prompt to look but is the kind of flag that
chance alone can produce. March, with persistent high rates in the months before, is the one to act on.
</details>

**7. A site's true screen-failure rate rises from 31 % to 50 %. Will KRI-01 usually catch it with a trailing
window of n = 12?**

<details><summary>Answer</summary>

No. With n = 12 the Amber limit is 8 failures (66.7 %), and a true 50 % site reaches it only about 19 % of the
time. To flag a 31 % to 50 % shift 80 % of the time you need more than 50 outcomes in the window. A 31 % to 73 %
shift (the size of S1) needs only about 13. See [Limits and power](#limits-and-power).
</details>
"""

LINKS_FOOTER = """## Further reading

- [Site KRIs](../../docs/article.md#site-kris): models, leave-one-out reference and BH q-values.
- [`kri_site_monthly.csv`](../../data_dictionary.md): column definitions.
- [False alarms and caveats](../../docs/article.md#false-alarms).
- [Limits and power](#limits-and-power): detection limits and power curves for any n, m and ρ.
- [QTL follow-through](#follow-one-qtl-through-time): Step 3 of the example.
- [Example](README.md): full 1–2 hour method tour.
"""


def limits_guide(limits_table_md: str, example_md: str, min_n_rows_md: str, amber12: int, red12: int) -> str:
    return f"""<a id="limits-and-power"></a>

## Appendix. Detection limits and power curves for any n, m and ρ

How large must a site's count be before the project flags it, and how often will a real shift be caught? Both are
functions of the denominator **n**, the reference rate **m** and the over-dispersion **ρ**. This guide shows how to
compute them by hand and with the helper module [`limits_power.py`](scripts/limits_power.py). It extends
[example Step 4](README.md#step-4-follow-one-site-kri-through-time-20-min) and the
[KRI follow-through](#step-4-follow-kri-01-for-site-107).

Rebuild this file from the repo root:

```powershell
uv run --with numpy --with scipy --with pandas --with matplotlib python case_studies/example/scripts/build_kri_case_study.py
```

## The model

- A point is x failures out of n. The reference gives m (pooled rate) and ρ (over-dispersion). For site KRIs both
  come from the *other* sites. For QTLs they come from the frozen Phase I baseline.
- With κ = 1/ρ − 1, α = m·κ and β = (1 − m)·κ, the count is `X ~ BetaBinomial(n, α, β)`. When ρ = 0 (φ ≤ 1) it is
  `Binomial(n, m)`.
- The tail probability of a count x is `P(X ≥ x)`, for a high-side metric. For a low-side metric (KRI-06) use
  `P(X ≤ x)`.

## The detection limit

The **detection limit** is the smallest count whose tail probability is below the threshold:

- **Warning / Amber:** smallest x with `P(X ≥ x) < 0.05`
- **Action / Red:** smallest x with `P(X ≥ x) < 0.005`

Expressed as a percentage, it is `100 · x / n`. This is exactly what the project stores in `warning_limit_pct` and
`action_limit_pct` for the QTLs, and what `rbqm_stats.limit_count` computes.

**There is no single detection limit.** It changes with n, with m and with ρ. For m = 0.313 and ρ = 0.0066 (the
site 107 reference in Mar 2026):

{limits_table_md}

![Detection limits against n](figures/limits_vs_n.png)

The limit narrows roughly as 1/√n. At n = 10 a site needs a 70 % failure rate to turn Amber. At n = 100 a 42 % rate
is enough.

How m and ρ move the limit (n = 12 and n = 50):

{example_md}

A higher m raises the limit, and a larger ρ fattens the tail, so it also raises the limit.

### Do it by hand for any n, m, ρ

1. Compute κ = 1/ρ − 1, α = m·κ, β = (1 − m)·κ.
2. For each count j from n downward, compute P(X = j) = C(n, j) · B(j + α, n − j + β) / B(α, β).
3. Add terms starting at j = n until the running sum reaches the threshold. The smallest j whose cumulative upper
   tail `P(X ≥ j)` is still below the threshold is the limit.

The [KRI follow-through](#how-the-red-in-2026-03-is-calculated-by-hand) works one such tail through
completely.

## Power: how often is a real shift caught?

**Power** is the probability that a site whose *true* failure rate is p₁ produces a count at or above the limit:

`power = P(Y ≥ x_limit)` with `Y ~ Binomial(n, p₁)`.

The limit `x_limit` comes from the reference (m, ρ) and is the same one used above. Power depends strongly on n and on
how far p₁ is from m. For m = 0.313, ρ = 0.0066 and the Amber threshold:

{min_n_rows_md}

![Power against n](figures/power_curve.png)

Notes:

- Power follows a **saw-tooth**, not a smooth curve, because counts are whole numbers. The minimum n in the table is
  the smallest n from which power stays at or above 80 %.
- The helper draws the site's own counts from a binomial (`true_rho = 0`). Pass `true_rho = rho` for a more
  conservative, over-dispersed site.
- A shift the size of S1 (about 31 % to 73 %) is caught with n around 13. A moderate shift to 50 % needs 60 outcomes
  or more, and that shift is mostly missed at the small n values typical of one site in a trailing 6-month window.
- Single-point power ignores persistence. In practice a real problem can flag again in later months, and a
  QTL's *two Warnings in a row* rule adds sensitivity that these numbers do not include.

## About the minimum denominator

`dim_metric.min_denominator` (10 for KRI-01) is a **data-sufficiency floor**: below it a point is Insufficient and
never OK. The documentation does not derive it from a power target. To choose a defensible minimum, pick a target such
as "80 % power to detect a rise from m to p₁ at α = 0.05" and solve for n with the helper below.

## Python helper

```python
import sys
sys.path.insert(0, "case_studies/example/scripts")
from limits_power import limit_count, limit_pct, power, power_curve, limits_table, min_n_for_power

m, rho = 0.313, 0.0066

limit_count(12, m, rho, 0.05)        # Amber limit at n = 12: {amber12}
limit_count(12, m, rho, 0.005)       # Red limit at n = 12: {red12}
power(12, m, rho, true_rate=0.73)    # chance a true 73 % site is flagged at n = 12
min_n_for_power(m, rho, true_rate=0.50, target=0.8)   # smallest n with 80 % power

limits_table(range(5, 101, 5), m, rho)                # the limit table for any n
power_curve(range(5, 61), m, rho, true_rate=0.5)      # the power curve for any n
```

Run `python case_studies/example/scripts/limits_power.py` for a printed table.
"""
