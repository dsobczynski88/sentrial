"""Build the KRI follow-through case study and the limits and power guide (SYNTHETIC DATA ONLY).

Run from anywhere; paths are relative to the repository root:

    uv run --with numpy --with scipy --with pandas --with matplotlib python case_studies/example/scripts/build_kri_case_study.py
    uv run --with numpy --with scipy --with pandas --with matplotlib python case_studies/example/scripts/build_kri_case_study.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

HERE = Path(__file__).resolve().parent
EXAMPLE = HERE.parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO))

import kri_review_content as content  # noqa: E402
import limits_power as lp  # noqa: E402
import rbqm_stats as st  # noqa: E402

DATA = REPO / "data"
FIGURES = EXAMPLE / "figures"
OUTPUT_MD = EXAMPLE / "study.md"

RAG_COLORS = {"Green": "green", "Amber": "orange", "Red": "red", "Insufficient": "lightgray"}
DPI = 150
SITE, METRIC = 107, "KRI-01"
LOW_SITE, LOW_METRIC = 204, "KRI-06"
REF_M, REF_RHO = 0.313, 0.0066  # site 107 reference, Mar 2026 (rounded; recomputed and verified in the build)


# -- formatting ----------------------------------------------------------------------------------

def fmt_month(ts) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m")


def fmt_num(value, digits: int = 1) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return f"{value:.{digits}f}"


def fmt_p(value) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if abs(value) < 1e-3:
        return f"{value:.2e}"
    return f"{value:.4f}"


# -- data ----------------------------------------------------------------------------------------

def load_frames() -> dict:
    kri = pd.read_csv(DATA / "kri_site_monthly.csv", parse_dates=["month"])
    subjects = pd.read_csv(DATA / "subjects.csv", parse_dates=["screening_outcome_date"])
    answer = pd.read_csv(DATA / "signals_answer_key.csv", parse_dates=["start_month"])
    detection = pd.read_csv(
        DATA / "signal_detection.csv", parse_dates=["start_month", "first_flag_month", "first_action_month"]
    )
    metric = pd.read_csv(DATA / "dim_metric.csv")
    return {"kri": kri, "subjects": subjects, "answer": answer, "detection": detection, "metric": metric}


def series(kri: pd.DataFrame, site: int, metric: str) -> pd.DataFrame:
    return kri[(kri.site_id == site) & (kri.metric_id == metric)].sort_values("month")


def first_month(df: pd.DataFrame, rag: str):
    sub = df[df.rag == rag]
    return None if sub.empty else sub.iloc[0].month


# -- hand calculation ----------------------------------------------------------------------------

def hand_calc(frames: dict, month: pd.Timestamp) -> dict:
    kri, subjects, metric = frames["kri"], frames["subjects"], frames["metric"]
    min_n = int(metric.loc[metric.metric_id == METRIC, "min_denominator"].iloc[0])
    end = month + pd.offsets.MonthEnd(0)
    start = month - pd.DateOffset(months=5)

    own = subjects[(subjects.site_id == SITE) & subjects.screening_outcome.isin(["Randomized", "Screen failure"])
                   & (subjects.screening_outcome_date >= start) & (subjects.screening_outcome_date <= end)]
    by_month = own.groupby([own.screening_outcome_date.dt.to_period("M"), "screening_outcome"]).size().unstack(
        fill_value=0).reindex(columns=["Randomized", "Screen failure"], fill_value=0)
    rows = [[str(p), str(int(r["Randomized"])), str(int(r["Screen failure"])),
             str(int(r["Randomized"] + r["Screen failure"]))] for p, r in by_month.iterrows()]
    x, n = int((own.screening_outcome == "Screen failure").sum()), int(len(own))
    rows.append(["**Total**", f"**{int((own.screening_outcome == 'Randomized').sum())}**", f"**{x}**", f"**{n}**"])
    window_table = content.md_table(["Outcome month", "Randomized", "Screen failure", "Total"], rows)

    mon = kri[(kri.metric_id == METRIC) & (kri.month == month)]
    row = mon[mon.site_id == SITE].iloc[0]
    assert (x, n) == (int(row.numerator), int(row.denominator)), "subjects.csv does not reproduce the CSV window"

    others = mon[(mon.site_id != SITE) & (mon.denominator >= min_n)]
    ox, on = others.numerator.astype(int).tolist(), others.denominator.astype(int).tolist()
    f = st.fit(ox, on)
    m, rho = f["m"], f["rho"]
    kappa = 1 / rho - 1
    alpha, beta = m * kappa, (1 - m) * kappa
    dist = stats.betabinom(n, alpha, beta)
    pmf_rows = [[str(j), f"{dist.pmf(j):.6f}"] for j in range(x, n + 1)]
    tail = float(dist.sf(x - 1))
    pmf_rows.append(["**Sum (`tail_p`)**", f"**{tail:.6f}**"])
    assert abs(tail - row.tail_p) < 1e-5, "hand calculation does not reproduce tail_p"

    tested = mon[mon.tail_p.notna()]
    ps = tested.tail_p.tolist()
    qs = st.bh(ps)
    rank = 1 + sum(p < row.tail_p for p in ps)
    q = qs[tested.index.get_loc(row.name)]
    assert abs(q - row.q_value) < 1e-5, "BH q does not reproduce q_value"

    return {
        "site": SITE, "month": fmt_month(month), "csv_tail": f"{row.tail_p:.6f}", "csv_q": f"{row.q_value:.6f}",
        "window_start": start.strftime("%d %b %Y").lstrip("0"), "window_end": end.strftime("%d %b %Y").lstrip("0"),
        "window_table": window_table, "x": x, "n": n, "rate": 100 * x / n, "min_n": min_n, "k": len(on),
        "sum_x": sum(ox), "sum_n": sum(on), "m": m, "ref_pct": float(row.reference_value),
        "chi2": f["chi2"], "df": f["df"], "phi": f["phi"], "n_bar": f["n_bar"], "rho": rho, "kappa": kappa,
        "alpha": alpha, "beta": beta, "pmf_table": content.md_table(["j", "P(X = j)"], pmf_rows), "tail": tail,
        "binom_tail": float(stats.binom(n, m).sf(x - 1)), "z": float(row.z_score), "n_tested": len(ps),
        "rank": rank, "p": float(row.tail_p), "bh_raw": float(row.tail_p) * len(ps) / rank, "q": q,
        "m_exact": m, "rho_exact": rho,
    }


# -- tables --------------------------------------------------------------------------------------

def kri01_table(df: pd.DataFrame, start: str) -> str:
    sub = df[df.month >= start]
    rows = [[fmt_month(r.month), str(int(r.numerator)), str(int(r.denominator)), fmt_num(r.site_value),
             fmt_num(r.reference_value), fmt_p(r.tail_p), fmt_p(r.q_value), str(r.rag)] for r in sub.itertuples()]
    return content.md_table(["month", "x", "n", "site %", "reference %", "tail_p", "q_value", "rag"], rows)


def kri01_bullets(df: pd.DataFrame, flag_end_note: str) -> str:
    computable = df[df.tail_p.notna()].iloc[0].month
    amber, red = first_month(df, "Amber"), first_month(df, "Red")
    flagged = df[df.rag.isin(["Amber", "Red"])]
    back = flagged.iloc[-1].month + pd.DateOffset(months=1)
    return "\n".join([
        f"- The first months are **Insufficient** (`rag_score = -1`): KRI-01 needs at least **10** screening outcomes in the "
        f"trailing 6-month window, so `site_value`, `reference_value`, `tail_p` and `q_value` are blank (not a data "
        f"error). Site 107 has enough data from **{computable.strftime('%b %Y')}** onward.",
        "- Compare `site_value` with `reference_value`, the pooled rate of the *other* sites (about 29 to 36 % in this "
        "window).",
        f"- The rate climbs from the problem start in Sep 2025, `rag` goes **Amber in {amber.strftime('%b %Y')}** and "
        f"**Red in {red.strftime('%b %Y')}**.",
        f"- {flag_end_note} Amber persists through Jun 2026 because the trailing window still holds the failing months; "
        f"the status returns to Green from **{back.strftime('%b %Y')}**.",
    ])


def q_note(frames: dict, month: pd.Timestamp) -> str:
    mon = frames["kri"][(frames["kri"].metric_id == METRIC) & (frames["kri"].month == month) & frames["kri"].tail_p.notna()]
    sig = mon[mon.q_value < 0.05]
    only = len(sig) == 1 and int(sig.iloc[0].site_id) == SITE
    return (f"Site {SITE} (p = {mon[mon.site_id == SITE].iloc[0].tail_p:.4f}) is "
            + ("the only site with q < 0.05." if only else f"one of {len(sig)} sites with q < 0.05."))


def kri06_summary(df: pd.DataFrame, start_month) -> str:
    counts = df.rag.value_counts().reindex(["Insufficient", "Green", "Amber", "Red"], fill_value=0)
    amber, red = first_month(df, "Amber"), first_month(df, "Red")
    rows = [[k, str(int(v))] for k, v in counts.items()]
    latest = df[df.rag != "Insufficient"].iloc[-1]
    tbl = content.md_table(["rag", "months"], rows)
    return (f"{tbl}\nFirst Amber **{fmt_month(amber)}**, first Red **{fmt_month(red)}**. The latest site rate is "
            f"{latest.site_value:.1f} per 100 visits against {latest.reference_value:.1f} for the other sites "
            f"(the problem starts in {fmt_month(start_month)}, but the cumulative window needs time to accumulate "
            f"evidence).")


PLANTED = [("S1", 107, "KRI-01"), ("S3", 204, "KRI-06"), ("S4", 303, "KRI-09"), ("S4", 303, "KRI-08")]


def is_planted(site: int, metric: str, month: pd.Timestamp, answer: pd.DataFrame) -> bool:
    for sid, s, mt in PLANTED:
        if s == site and mt == metric:
            start = answer.loc[answer.signal_id == sid, "start_month"].iloc[0]
            return month >= start
    return False


def step5_tables(frames: dict) -> dict:
    kri, answer = frames["kri"], frames["answer"]
    month = kri.month.max()
    cur = kri[kri.month == month]
    evaluable = cur[cur.rag != "Insufficient"]
    stat_eval = evaluable[evaluable.metric_id != "KRI-11"]
    flags = cur[cur.rag.isin(["Amber", "Red"])].copy()
    flags["planted"] = [is_planted(int(r.site_id), r.metric_id, r.month, answer) for r in flags.itertuples()]
    flags = flags.sort_values(["rag", "tail_p"], ascending=[False, True])

    month_rows = []
    for mid, g in cur.groupby("metric_id"):
        ev = g[g.rag != "Insufficient"]
        month_rows.append([mid, str(len(ev)), str((ev.rag == "Amber").sum()), str((ev.rag == "Red").sum())])
    month_table = content.md_table(["KRI", "evaluable sites", "Amber", "Red"], month_rows)

    flag_rows = [[str(int(r.site_id)), r.metric_id, fmt_num(r.site_value), fmt_num(r.reference_value),
                  fmt_p(r.tail_p), fmt_p(r.q_value), r.rag, "yes" if r.planted else "no",
                  "yes" if (pd.notna(r.q_value) and r.q_value < 0.05) else "no"] for r in flags.itertuples()]
    flags_table = content.md_table(
        ["site", "KRI", "site value", "reference", "tail_p", "q_value", "rag", "planted signal", "q < 0.05"], flag_rows)

    allm = kri[kri.rag != "Insufficient"]
    per = allm.groupby("metric_id").rag.value_counts().unstack(fill_value=0).reindex(columns=["Green", "Amber", "Red"],
                                                                                    fill_value=0)
    per["evaluable"] = per.sum(axis=1)
    per["flag %"] = 100 * (per.Amber + per.Red) / per.evaluable
    all_rows = [[mid, str(int(r.evaluable)), str(int(r.Amber)), str(int(r.Red)), f"{r['flag %']:.1f}"]
                for mid, r in per.iterrows()]
    overall_table = content.md_table(["KRI", "evaluable site-months", "Amber", "Red", "Amber or Red %"], all_rows)
    total = int(per.evaluable.sum())
    nflag = int(per.Amber.sum() + per.Red.sum())
    stat = per.drop(index="KRI-11")
    stat_pct = 100 * (stat.Amber.sum() + stat.Red.sum()) / stat.evaluable.sum()
    top = per["flag %"].idxmax()
    overall_text = (f"Across all months, {nflag} of {total} evaluable site-KRI-months ({100 * nflag / total:.1f} %) are Amber "
                    f"or Red. The KRI with the highest share is **{top}** ({per.loc[top, 'flag %']:.1f} %), a fixed "
                    f"operational target rather than a statistical test. Without KRI-11 the share is "
                    f"{stat_pct:.1f} %, close to the nominal 5 % that chance alone would give.")
    return {
        "month": month, "month_table": month_table, "flags_table": flags_table, "n_flags": len(flags),
        "n_eval": len(evaluable), "expected": 0.05 * len(stat_eval), "n_stat_eval": len(stat_eval),
        "n_stat_flags": int(len(flags[flags.metric_id != "KRI-11"])), "n_planted": int(flags.planted.sum()),
        "n_q_sig": int((flags.q_value < 0.05).sum()), "overall_table": overall_table, "overall_text": overall_text,
        "per": per,
    }


# -- limits and power tables ----------------------------------------------------------------------

def limits_tables() -> dict:
    ns = [5, 8, 10, 12, 15, 20, 30, 50, 100]
    t = lp.limits_table(ns, REF_M, REF_RHO)
    limits_md = content.md_table(
        ["n", "Amber x ≥", "Amber %", "Red x ≥", "Red %"],
        [[str(r.n), str(r.warning_x), fmt_num(r.warning_pct), str(r.action_x), fmt_num(r.action_pct)]
         for r in t.itertuples()])

    ex_rows = []
    for n in (12, 50):
        for label, m, rho in (("reference (m = 0.313, ρ = 0.0066)", REF_M, REF_RHO), ("m = 0.40", 0.40, REF_RHO),
                              ("ρ = 0 (binomial)", REF_M, 0.0), ("ρ = 0.03", REF_M, 0.03)):
            w, a = lp.limit_count(n, m, rho, lp.WARNING_TAIL), lp.limit_count(n, m, rho, lp.ACTION_TAIL)
            ex_rows.append([str(n), label, "none" if w is None else str(w), "none" if a is None else str(a)])
    example_md = content.md_table(["n", "reference", "Amber x ≥", "Red x ≥"], ex_rows)

    pw_rows = []
    for p1 in (0.40, 0.50, 0.60, 0.73):
        row = [f"{p1:.0%}"] + [f"{lp.power(n, REF_M, REF_RHO, p1):.2f}" for n in (10, 12, 20, 50)]
        mn = lp.min_n_for_power(REF_M, REF_RHO, p1, 0.8)
        row.append("not reached by 500" if mn is None else str(mn))
        pw_rows.append(row)
    power_md = content.md_table(
        ["true rate p₁", "power n = 10", "n = 12", "n = 20", "n = 50", "min n for 80 % power"], pw_rows)
    return {"limits_md": limits_md, "example_md": example_md, "power_md": power_md,
            "amber12": lp.limit_count(12, REF_M, REF_RHO, 0.05), "red12": lp.limit_count(12, REF_M, REF_RHO, 0.005)}


# -- figures -------------------------------------------------------------------------------------

def _save(fig, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def plot_site_vs_reference(df: pd.DataFrame, path: Path) -> None:
    d = df[df.tail_p.notna()]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(d.month, d.site_value, color="steelblue", alpha=0.4)
    ax.scatter(d.month, d.site_value, c=d.rag.map(RAG_COLORS), s=70, zorder=3, edgecolors="k", linewidths=0.4)
    ax.plot(d.month, d.reference_value, "k--", label="Other sites (reference)")
    ax.axvline(pd.Timestamp("2025-09-01"), color="gray", ls=":", label="Problem starts (Sep 2025)")
    ax.axvline(pd.Timestamp("2026-06-01"), color="purple", ls=":", label="CAPA effective (Jun 2026)")
    ax.set_ylabel("Screen failure rate, trailing 6 months (%)")
    ax.set_title("KRI-01, site 107: rate vs other sites (points coloured by RAG)")
    ax.legend()
    _save(fig, path)


def plot_tail_p(df: pd.DataFrame, path: Path) -> None:
    d = df[df.tail_p.notna()]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.semilogy(d.month, d.tail_p, "o-", label="tail_p")
    ax.semilogy(d.month, d.q_value, "s--", color="gray", label="q_value (BH)")
    ax.axhline(0.05, color="orange", ls="--", label="Amber threshold (0.05)")
    ax.axhline(0.005, color="red", ls="--", label="Red threshold (0.005)")
    ax.set_ylabel("p-value (log scale)")
    ax.set_title("KRI-01, site 107: tail_p and q_value")
    ax.legend()
    _save(fig, path)


def plot_p_vs_q(frames: dict, month: pd.Timestamp, path: Path) -> None:
    kri = frames["kri"]
    mon = kri[(kri.metric_id == METRIC) & (kri.month == month) & kri.tail_p.notna()]
    fig, ax = plt.subplots(figsize=(6, 6))
    other = mon[mon.site_id != SITE]
    ax.scatter(other.tail_p, other.q_value, s=40, color="steelblue", label="Other sites")
    me = mon[mon.site_id == SITE]
    ax.scatter(me.tail_p, me.q_value, s=120, color="red", zorder=3, label=f"Site {SITE}")
    ax.plot([1e-4, 1], [1e-4, 1], "k:", alpha=0.5, label="q = p")
    ax.axhline(0.05, color="orange", ls="--")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("tail_p")
    ax.set_ylabel("q_value")
    ax.set_title(f"KRI-01, {fmt_month(month)}: {len(mon)} sites tested")
    ax.legend()
    _save(fig, path)


def plot_kri06(df: pd.DataFrame, path: Path) -> None:
    d = df[df.tail_p.notna()]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(d.month, d.site_value, color="steelblue", alpha=0.4)
    ax.scatter(d.month, d.site_value, c=d.rag.map(RAG_COLORS), s=70, zorder=3, edgecolors="k", linewidths=0.4)
    ax.plot(d.month, d.reference_value, "k--", label="Other sites (reference)")
    ax.set_ylabel("AEs per 100 post-baseline visits")
    ax.set_title("KRI-06, site 204: low values are the risk (lower tail)")
    ax.legend()
    _save(fig, path)


def plot_flags_by_kri(per: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(per.index, per.Amber, color="orange", label="Amber")
    ax.bar(per.index, per.Red, bottom=per.Amber, color="red", label="Red")
    ax.set_ylabel("Flagged site-months (all months)")
    ax.set_title("Amber and Red flags per KRI")
    ax.tick_params(axis="x", rotation=45)
    ax.legend()
    _save(fig, path)


def plot_limits_vs_n(path: Path) -> None:
    ns = np.arange(5, 101)
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.step(ns, [lp.limit_pct(n, REF_M, REF_RHO, 0.05) for n in ns], where="mid", color="orange", label="Amber / Warning")
    ax.step(ns, [lp.limit_pct(n, REF_M, REF_RHO, 0.005) for n in ns], where="mid", color="red", label="Red / Action")
    ax.axhline(100 * REF_M, color="k", ls="--", label="Reference rate m")
    ax.axvline(10, color="gray", ls=":", label="KRI-01 minimum n = 10")
    ax.set_xlabel("Denominator n")
    ax.set_ylabel("Detection limit (% of n)")
    ax.set_ylim(0, 105)
    ax.set_title("Detection limits against n (m = 0.313, ρ = 0.0066)")
    ax.legend()
    _save(fig, path)


def plot_power_curve(path: Path) -> None:
    ns = list(range(5, 81))
    fig, ax = plt.subplots(figsize=(10, 5))
    for p1 in (0.40, 0.50, 0.60, 0.73):
        pc = lp.power_curve(ns, REF_M, REF_RHO, p1)
        ax.plot(pc.n, pc.power, label=f"true rate {p1:.0%}")
    ax.axhline(0.8, color="k", ls="--", label="80 % power")
    ax.axvline(10, color="gray", ls=":")
    ax.set_xlabel("Denominator n")
    ax.set_ylabel("Power (Amber threshold)")
    ax.set_title("Chance a real shift is flagged (m = 0.313, ρ = 0.0066)")
    ax.legend()
    _save(fig, path)


def write_figures(frames: dict, month_red: pd.Timestamp, per: pd.DataFrame, figures_dir: Path = FIGURES) -> list[Path]:
    figures_dir.mkdir(parents=True, exist_ok=True)
    kri = frames["kri"]
    s107, s204 = series(kri, SITE, METRIC), series(kri, LOW_SITE, LOW_METRIC)
    paths = {n: figures_dir / n for n in [
        "kri01_site_vs_reference.png", "kri01_tail_p.png", "kri01_p_vs_q.png", "kri06_site204.png",
        "kri_flags_by_kri.png", "limits_vs_n.png", "power_curve.png"]}
    plot_site_vs_reference(s107, paths["kri01_site_vs_reference.png"])
    plot_tail_p(s107, paths["kri01_tail_p.png"])
    plot_p_vs_q(frames, month_red, paths["kri01_p_vs_q.png"])
    plot_kri06(s204, paths["kri06_site204.png"])
    plot_flags_by_kri(per, paths["kri_flags_by_kri.png"])
    plot_limits_vs_n(paths["limits_vs_n.png"])
    plot_power_curve(paths["power_curve.png"])
    return list(paths.values())


# -- markdown ------------------------------------------------------------------------------------

def build_markdown(frames: dict) -> tuple[str, str, pd.Timestamp, pd.DataFrame]:
    kri, answer, detection = frames["kri"], frames["answer"], frames["detection"]
    s1_key = answer.loc[answer.signal_id == "S1"].iloc[0]
    s1_det = detection.loc[(detection.signal_id == "S1") & (detection.metric_id == METRIC)].iloc[0]
    s3_key = answer.loc[answer.signal_id == "S3"].iloc[0]
    s107, s204 = series(kri, SITE, METRIC), series(kri, LOW_SITE, LOW_METRIC)
    month_red = pd.Timestamp(s1_det.first_action_month)

    h = hand_calc(frames, month_red)
    assert abs(h["m_exact"] - REF_M) < 0.001 and abs(h["rho_exact"] - REF_RHO) < 0.0001, \
        "REF_M / REF_RHO in limits tables no longer match the site 107 reference"
    s5 = step5_tables(frames)

    chart06 = "![KRI-06 site 204 rate vs the other sites](figures/kri06_site204.png)"
    lt = limits_tables()

    parts = [
        content.INTRO,
        content.section_context(
            story=str(s1_key.story), mechanism=str(s1_key.mechanism), effect=str(s1_key.effect_size),
            start_month=fmt_month(s1_key.start_month), first_flag=fmt_month(s1_det.first_flag_month),
            first_action=fmt_month(s1_det.first_action_month), months_to_flag=int(s1_det.months_to_flag),
            months_to_action=int(s1_det.months_to_action)),
        content.section_step4(
            kri01_bullets(s107, "A CAPA (corrective and preventive action, retraining) takes effect in Jun 2026."),
            kri01_table(s107, "2025-09-01"), q_note(frames, month_red)),
        content.section_kri06(kri06_summary(s204, s3_key.start_month), chart06),
        content.section_hand_calc(h),
        content.section_step5(
            fmt_month(s5["month"]), s5["month_table"], s5["flags_table"], s5["n_flags"], s5["n_eval"], s5["expected"],
            s5["n_planted"], s5["n_q_sig"], s5["overall_table"], s5["overall_text"], s5["n_stat_eval"],
            s5["n_stat_flags"]),
        content.CHECK_QUESTIONS,
        content.LINKS_FOOTER,
    ]
    kri_md = "\n".join(parts)
    limits_md = content.limits_guide(lt["limits_md"], lt["example_md"], lt["power_md"], lt["amber12"], lt["red12"])
    return kri_md, limits_md, month_red, s5["per"]


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="Verify the KRI and appendix regions of study.md and their figures match a fresh build.")
    args = parser.parse_args()

    frames = load_frames()
    kri_md, limits_md, month_red, per = build_markdown(frames)

    def regions_match(text: str) -> bool:
        return (
            content.region_body(text, content.KRI_START, content.KRI_END) == kri_md.strip("\n")
            and content.region_body(text, content.APPENDIX_START, content.APPENDIX_END) == limits_md.strip("\n")
        )

    if args.check:
        import tempfile

        errors = 0
        current = OUTPUT_MD.read_text(encoding="utf-8") if OUTPUT_MD.exists() else ""
        if not regions_match(current):
            print("KRI or appendix region of study.md is out of date.", file=sys.stderr)
            errors += 1
        with tempfile.TemporaryDirectory() as tmp:
            for built in write_figures(frames, month_red, per, Path(tmp)):
                committed = FIGURES / built.name
                if not committed.exists() or file_digest(built) != file_digest(committed):
                    print(f"Figure out of date: {committed.relative_to(REPO)}", file=sys.stderr)
                    errors += 1
        return errors

    current = OUTPUT_MD.read_text(encoding="utf-8") if OUTPUT_MD.exists() else content.SKELETON
    current = content.splice(current, content.KRI_START, content.KRI_END, kri_md)
    current = content.splice(current, content.APPENDIX_START, content.APPENDIX_END, limits_md)
    OUTPUT_MD.write_text(current, encoding="utf-8", newline="\n")
    print(f"Wrote KRI and appendix regions of {OUTPUT_MD.relative_to(REPO)}")
    for p in write_figures(frames, month_red, per):
        print(f"Wrote {p.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
