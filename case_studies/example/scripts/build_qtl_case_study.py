"""Build the QTL follow-through case study markdown and figures (SYNTHETIC DATA ONLY).

Run from anywhere; paths are relative to the repository root:

    uv run --with pandas --with matplotlib --with statsmodels python case_studies/example/scripts/build_qtl_case_study.py
    uv run --with pandas --with matplotlib --with statsmodels python case_studies/example/scripts/build_qtl_case_study.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

import qtl_review_content as content

HERE = Path(__file__).resolve().parent
EXAMPLE = HERE.parent
REPO = HERE.parents[2]
DATA = REPO / "data"
FIGURES = EXAMPLE / "figures"
OUTPUT_MD = EXAMPLE / "study.md"

STATUS_COLORS = {"OK": "green", "Warning": "orange", "Action": "red", "Insufficient": "lightgray"}
AMENDMENT = pd.Timestamp("2025-11-01")
DPI = 150


def fmt_month(ts: pd.Timestamp) -> str:
    return ts.strftime("%Y-%m")


def fmt_pct(value: float | None, digits: int = 2) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return f"{value:.{digits}f}"


def fmt_p(value: float | None) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if abs(value) < 1e-3:
        return f"{value:.2e}"
    return f"{value:.4f}"


def load_frames() -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    qtl = pd.read_csv(DATA / "qtl_monthly.csv", parse_dates=["month"])
    answer = pd.read_csv(DATA / "signals_answer_key.csv", parse_dates=["start_month"])
    detection = pd.read_csv(
        DATA / "signal_detection.csv", parse_dates=["start_month", "first_flag_month", "first_action_month"]
    )
    s2_key = answer.loc[answer.signal_id == "S2"].iloc[0]
    s2_det = detection.loc[(detection.signal_id == "S2") & (detection.metric_id == "QTL-IPD")].iloc[0]
    return qtl, s2_key, s2_det


def ipd_monthly_table(ipd: pd.DataFrame) -> str:
    headers = [
        "month",
        "x",
        "n",
        "rate %",
        "baseline %",
        "warning %",
        "action %",
        "tail_p",
        "status",
        "status_rule",
    ]
    rows: list[list[str]] = []
    for _, r in ipd.iterrows():
        rows.append(
            [
                fmt_month(r.month),
                str(int(r.x)) if pd.notna(r.x) else "0",
                str(int(r.n)) if pd.notna(r.n) else "0",
                fmt_pct(r.rate_pct),
                fmt_pct(r.baseline_pct, 3),
                fmt_pct(r.warning_limit_pct),
                fmt_pct(r.action_limit_pct),
                fmt_p(r.tail_p),
                str(r.status),
                str(r.status_rule) if pd.notna(r.status_rule) else "",
            ]
        )
    return content.md_table(headers, rows)


def compare_status_table(qtl: pd.DataFrame, start: str, end: str) -> str:
    ipd = qtl[qtl.metric_id == "QTL-IPD"]
    months = ipd[(ipd.month >= start) & (ipd.month <= end)].month.drop_duplicates().sort_values()
    headers = ["month", "Monthly status", "Cumulative status"]
    rows: list[list[str]] = []
    for m in months:
        mon = ipd[(ipd.month == m) & (ipd.series == "Monthly")].iloc[0]
        cum = ipd[(ipd.month == m) & (ipd.series == "Cumulative")].iloc[0]
        rows.append([fmt_month(m), str(mon.status), str(cum.status)])
    return content.md_table(headers, rows)


def first_status_month(ipd: pd.DataFrame, series: str, status: str) -> str:
    sub = ipd[(ipd.series == series) & (ipd.status == status)].sort_values("month")
    if sub.empty:
        return "(none)"
    return fmt_month(sub.iloc[0].month)


def sae_summary(sae: pd.DataFrame) -> str:
    counts = sae.status.value_counts().reindex(["Insufficient", "OK", "Warning", "Action"], fill_value=0)
    n_zero = int((sae.n == 0).sum())
    n_below_min = int(((sae.n > 0) & (sae.n < 5)).sum())
    lines = [
        "| Stat | Value |",
        "| --- | --- |",
        f"| Monthly months | {len(sae)} |",
        f"| Insufficient | {int(counts.get('Insufficient', 0))} |",
        f"| OK | {int(counts.get('OK', 0))} |",
        f"| Warning | {int(counts.get('Warning', 0))} |",
        f"| Action | {int(counts.get('Action', 0))} |",
        f"| Months with n = 0 | {n_zero} |",
        f"| Months with 0 < n < 5 | {n_below_min} |",
        "",
        "Early months with no SAEs in the month cannot support a rate; months with one to four SAEs stay "
        "**Insufficient** even when the observed rate looks high (for example 100 % with a single event).",
    ]
    return "\n".join(lines)


def plot_ipd_monthly_limits(ipd: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(ipd.month, ipd.rate_pct, marker="o", label="Monthly rate")
    ax.plot(ipd.month, ipd.baseline_pct, "k--", label="Baseline")
    ax.step(ipd.month, ipd.warning_limit_pct, where="mid", color="orange", label="Warning limit")
    ax.step(ipd.month, ipd.action_limit_pct, where="mid", color="red", label="Action limit")
    ax.axvline(AMENDMENT, color="gray", ls=":", label="Amendment 2 (Nov 2025)")
    ax.set_ylabel("Rate (%)")
    ax.set_title("QTL-IPD – Monthly")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def plot_ipd_monthly_status(ipd: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(ipd.month, ipd.rate_pct, color="steelblue", alpha=0.4)
    ax.scatter(ipd.month, ipd.rate_pct, c=ipd.status.map(STATUS_COLORS), s=70, zorder=3)
    ax.axvline(AMENDMENT, color="gray", ls=":")
    ax.set_title("QTL-IPD – Monthly, coloured by status")
    ax.set_ylabel("Rate (%)")
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def plot_ipd_monthly_vs_cumulative(qtl: pd.DataFrame, baseline_pct: float, path: Path) -> None:
    ipd_all = qtl[qtl.metric_id == "QTL-IPD"]
    fig, ax = plt.subplots(figsize=(10, 5))
    for name, g in ipd_all.groupby("series"):
        ax.plot(g.month, g.rate_pct, marker="o", label=name)
    ax.axhline(baseline_pct, color="k", ls="--", label="Baseline")
    ax.axvline(AMENDMENT, color="gray", ls=":")
    ax.set_ylabel("Rate (%)")
    ax.set_title("QTL-IPD – Monthly vs Cumulative")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def plot_sae_denominators(sae: pd.DataFrame, path: Path) -> None:
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    a1.bar(sae.month, sae.n, width=20, color="steelblue")
    a1.set_ylabel("Denominator n")
    a1.set_title("QTL-SAE – small denominators")
    a1.axhline(5, color="red", ls="--", alpha=0.5, label="min n = 5")
    a2.scatter(sae.month, sae.rate_pct, c=sae.status.map(STATUS_COLORS), s=70)
    a2.set_ylabel("Rate (%)")
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def plot_sae_wilson(sae_pos: pd.DataFrame, path: Path) -> None:
    lo, hi = proportion_confint(sae_pos.x, sae_pos.n, method="wilson")
    rate = sae_pos.x / sae_pos.n * 100
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.errorbar(
        sae_pos.month,
        rate,
        yerr=[rate - lo * 100, hi * 100 - rate],
        fmt="o",
        capsize=4,
        label="Rate ± 95% CI",
    )
    ax.axhline(sae_pos.baseline_pct.iloc[0], color="k", ls="--", label="Baseline")
    ax.set_ylabel("Rate (%)")
    ax.set_title("QTL-SAE – monthly rate with Wilson 95% CI")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def plot_sae_ewma(qtl: pd.DataFrame, path: Path) -> None:
    cols = qtl[qtl.metric_id == "QTL-SAE"]
    cum = cols[cols.series == "Cumulative"].sort_values("month")
    mon = cols[cols.series == "Monthly"].sort_values("month")
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(mon.month, mon.rate_pct, "o-", alpha=0.3, label="Monthly (noisy)")
    ax.plot(mon.month, mon.ewma_pct, label="EWMA")
    band_low = mon.baseline_pct - (mon.ewma_limit3_pct - mon.baseline_pct)
    ax.fill_between(mon.month, band_low, mon.ewma_limit3_pct, color="red", alpha=0.1, label="EWMA 3σ band")
    ax.plot(cum.month, cum.rate_pct, label="Cumulative")
    ax.axhline(mon.baseline_pct.iloc[0], color="k", ls="--")
    ax.set_ylabel("Rate (%)")
    ax.set_title("QTL-SAE – monthly, EWMA, and cumulative")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def build_markdown(qtl: pd.DataFrame, s2_key: pd.Series, s2_det: pd.Series) -> str:
    ipd = qtl[(qtl.metric_id == "QTL-IPD") & (qtl.series == "Monthly")].sort_values("month")
    ipd_all = qtl[qtl.metric_id == "QTL-IPD"]
    sae = qtl[(qtl.metric_id == "QTL-SAE") & (qtl.series == "Monthly")].sort_values("month")
    sae_pos = sae[sae.n > 0].copy()

    monthly_bullets = """- Before **Nov 2025**, once `n ≥ 50`, `rate_pct` stays near `baseline_pct` (~2.5 %) and `status` is **OK**.
- From **Nov 2025** (amendment 2), the monthly rate jumps to **5.4 %**; `status` becomes **Warning**, then **Action** in **Dec 2025** (6.5 %).
- `warning_limit_pct` and `action_limit_pct` **change every month** because limits depend on that month's denominator `n` — fewer visits mean wider limits."""

    compare_narrative = (
        "Switch to `series = Cumulative`. Through **Jan 2026** the cumulative rate still looks like pre-amendment "
        "history: status stays **OK** while the **Monthly** series is already at Action. That lag is expected — "
        "cumulative numerators and denominators include every normal month before the amendment."
    )

    parts = [
        content.INTRO,
        "",
        content.section_s2_context(
            story=str(s2_key.story),
            mechanism=str(s2_key.mechanism),
            effect_size=str(s2_key.effect_size),
            start_month=fmt_month(pd.Timestamp(s2_key.start_month)),
            first_flag_month=fmt_month(pd.Timestamp(s2_det.first_flag_month)),
            first_action_month=fmt_month(pd.Timestamp(s2_det.first_action_month)),
            months_to_flag=int(s2_det.months_to_flag),
            months_to_action=int(s2_det.months_to_action),
        ),
        "",
        content.section_ipd_monthly(monthly_bullets, ipd_monthly_table(ipd)),
        "",
        content.section_ipd_compare(
            compare_narrative,
            compare_status_table(qtl, "2025-10-01", "2026-06-01"),
            first_cum_warning=first_status_month(ipd_all, "Cumulative", "Warning"),
            first_cum_action=first_status_month(ipd_all, "Cumulative", "Action"),
        ),
        "",
        content.section_sae(sae_summary(sae)),
        "",
        content.LINKS_FOOTER,
    ]
    return "\n".join(parts)


def write_figures(qtl: pd.DataFrame, figures_dir: Path = FIGURES) -> list[Path]:
    figures_dir.mkdir(parents=True, exist_ok=True)
    ipd = qtl[(qtl.metric_id == "QTL-IPD") & (qtl.series == "Monthly")].sort_values("month")
    sae = qtl[(qtl.metric_id == "QTL-SAE") & (qtl.series == "Monthly")].sort_values("month")
    sae_pos = sae[sae.n > 0]
    baseline = float(ipd.baseline_pct.iloc[0])

    paths = [
        figures_dir / "qtl_ipd_monthly_limits.png",
        figures_dir / "qtl_ipd_monthly_status.png",
        figures_dir / "qtl_ipd_monthly_vs_cumulative.png",
        figures_dir / "qtl_sae_denominators.png",
        figures_dir / "qtl_sae_wilson_ci.png",
        figures_dir / "qtl_sae_ewma_vs_cumulative.png",
    ]
    plot_ipd_monthly_limits(ipd, paths[0])
    plot_ipd_monthly_status(ipd, paths[1])
    plot_ipd_monthly_vs_cumulative(qtl, baseline, paths[2])
    plot_sae_denominators(sae, paths[3])
    plot_sae_wilson(sae_pos, paths[4])
    plot_sae_ewma(qtl, paths[5])
    return paths


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify the QTL region of study.md and its figures match a fresh build (no writes).",
    )
    args = parser.parse_args()

    qtl, s2_key, s2_det = load_frames()
    md = build_markdown(qtl, s2_key, s2_det)

    if args.check:
        import tempfile

        errors = 0
        current = OUTPUT_MD.read_text(encoding="utf-8") if OUTPUT_MD.exists() else ""
        if content.region_body(current, content.QTL_START, content.QTL_END) != md.strip("\n"):
            print("QTL region of study.md is out of date.", file=sys.stderr)
            errors += 1
        with tempfile.TemporaryDirectory() as tmp:
            built = write_figures(qtl, Path(tmp))
            for built_path in built:
                committed = FIGURES / built_path.name
                if not committed.exists() or file_digest(built_path) != file_digest(committed):
                    print(f"Figure out of date: {committed.relative_to(REPO)}", file=sys.stderr)
                    errors += 1
        return errors

    fig_paths = write_figures(qtl)
    current = OUTPUT_MD.read_text(encoding="utf-8") if OUTPUT_MD.exists() else content.SKELETON
    OUTPUT_MD.write_text(
        content.splice(current, content.QTL_START, content.QTL_END, md),
        encoding="utf-8",
        newline="\n",
    )
    print(f"Wrote QTL region of {OUTPUT_MD.relative_to(REPO)}")
    for p in fig_paths:
        print(f"Wrote {p.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())