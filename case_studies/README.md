# Case studies

Worked examples on the synthetic RENAL-PD-301 dataset. They extend the [quick path](../docs/getting-started/quick-path.md)
with charts and tables you can read in the browser without opening a notebook.

| Study | Output | Build |
| --- | --- | --- |
| **QTL follow-through** (Step 3) | [`qtl_follow_through.md`](qtl_follow_through.md) | `build_qtl_case_study.py` |
| **KRI follow-through** (Steps 4 and 5, check your understanding) | [`kri_follow_through.md`](kri_follow_through.md) | `build_kri_case_study.py` |
| **Limits and power** (any n, m, ρ) | [`limits_and_power.md`](limits_and_power.md) | `build_kri_case_study.py`, helper `limits_power.py` |

## Regenerate the QTL case study

From the repository root:

```powershell
uv run --with pandas --with matplotlib --with statsmodels python case_studies/build_qtl_case_study.py
```

This writes `qtl_follow_through.md` and PNGs under `figures/`. Commit those artifacts so GitHub renders the
case study without running Python.

Verify committed outputs still match the data:

```powershell
uv run --with pandas --with matplotlib --with statsmodels python case_studies/build_qtl_case_study.py --check
```

## Regenerate the KRI case study and the limits and power guide

```powershell
uv run --with numpy --with scipy --with pandas --with matplotlib python case_studies/build_kri_case_study.py
uv run --with numpy --with scipy --with pandas --with matplotlib python case_studies/build_kri_case_study.py --check
```

This writes `kri_follow_through.md`, `limits_and_power.md` and the `kri_*`, `limits_vs_n` and `power_curve` PNGs under
`figures/`. The build recomputes the Mar 2026 hand calculation from `subjects.csv` and fails if it does not match
`kri_site_monthly.csv`.

Use the helper directly for any n, m and ρ:

```python
import sys; sys.path.insert(0, "case_studies")
from limits_power import limit_count, power
limit_count(12, 0.313, 0.0066, 0.05)   # Amber limit
power(12, 0.313, 0.0066, 0.73)         # chance a true 73 % site is flagged
```

## Interactive notebook

[`notebooks/qtl_follow_through.ipynb`](notebooks/qtl_follow_through.ipynb) runs the same Step 3 analysis for
exploration. The markdown file above is the canonical static document.