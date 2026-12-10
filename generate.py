"""Generate the synthetic RBQM dataset (SYNTHETIC DATA ONLY - no real study, site, subject or person).

    python generate.py [--seed 301] [--out .] [--check] [--no-pbip]

Writes ``data/*.csv``, ``manifest.json``, ``data_dictionary.csv`` / ``.md`` and
``case_studies/example/pbip/`` (Power BI starter report).
The same seed always produces byte-identical CSV files. ``--check`` regenerates in memory and verifies determinism,
keys, dates, recomputed results and the Power BI field references.

Method: study-level QTLs are judged against a frozen Phase I beta-binomial baseline from three completed prior
studies; site-level KRIs compare each site with the other sites.
See README.md.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import sys
from calendar import monthrange
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np

import rbqm_stats as st
from schema import RELATIONSHIPS, TABLES, columns, types

HERE = Path(__file__).resolve().parent
PROFILE = st.Profile()
SITE_KRI_MIN = 10

# -- calendar helpers ------------------------------------------------------------------------------


def month_start(d: date) -> date:
    return d.replace(day=1)


def add_months(d: date, k: int) -> date:
    y, m = divmod(d.month - 1 + k, 12)
    return date(d.year + y, m + 1, 1)


def month_end(d: date) -> date:
    return d.replace(day=monthrange(d.year, d.month)[1])


def months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + b.month - a.month


def month_list(start: date, cut: date) -> list[date]:
    out, m = [], month_start(start)
    while m <= cut:
        out.append(m)
        m = add_months(m, 1)
    return out


# -- configuration ---------------------------------------------------------------------------------

COUNTRIES = [("USA", "United States", "North America", 14, 101), ("DEU", "Germany", "Europe", 10, 201),
             ("ESP", "Spain", "Europe", 8, 301), ("JPN", "Japan", "Asia-Pacific", 8, 401)]

SF_REASONS = [  # (reason, criterion, weight)
    ("eGFR / residual kidney function outside range", "I3", 0.30),
    ("Weekly Kt/V below inclusion threshold", "I4", 0.15),
    ("Haemoglobin outside range", "I6", 0.12),
    ("Peritonitis within 3 months", "E2", 0.12),
    ("Uncontrolled hypertension", "E5", 0.08),
    ("Consent withdrawn before randomization", "-", 0.10),
    ("Other eligibility criterion", "other", 0.13),
]
DISC_REASONS = [("Adverse event", 0.30), ("Withdrawal by subject", 0.25), ("Transfer to haemodialysis", 0.20),
                ("Kidney transplant", 0.12), ("Lost to follow-up", 0.08), ("Death", 0.05)]
PD_CATEGORIES = [  # (category, description, weight, P(important))
    ("Visit schedule", "Visit performed outside the protocol window", 0.30, 0.05),
    ("Study procedures", "Protocol-required assessment not performed", 0.25, 0.20),
    ("IP administration", "Dialysis prescription not per protocol", 0.15, 0.40),
    ("Lab / sample handling", "Sample processed outside stability limits", 0.15, 0.15),
    ("Eligibility", "Subject randomized without meeting an eligibility criterion", 0.05, 0.90),
    ("Safety reporting", "AE not recorded within the required timeframe", 0.10, 0.50),
]
ICF_DESCRIPTIONS = ["Consent signed on an outdated ICF version", "ICF signed after the first study procedure",
                    "ICF page missing subject initials"]
AE_TERMS = [  # (SOC, PT, weight, P(serious))
    ("Infections and infestations", "Peritonitis", 0.12, 0.45),
    ("Infections and infestations", "Catheter site infection", 0.10, 0.10),
    ("Metabolism and nutrition disorders", "Hyperkalaemia", 0.10, 0.10),
    ("Metabolism and nutrition disorders", "Fluid overload", 0.09, 0.20),
    ("Vascular disorders", "Hypotension", 0.09, 0.05),
    ("Vascular disorders", "Hypertension", 0.08, 0.03),
    ("Gastrointestinal disorders", "Abdominal pain", 0.10, 0.03),
    ("Gastrointestinal disorders", "Nausea", 0.08, 0.0),
    ("General disorders", "Fatigue", 0.08, 0.0),
    ("General disorders", "Oedema peripheral", 0.08, 0.02),
    ("Blood and lymphatic system disorders", "Anaemia", 0.08, 0.05),
]
SCHEDULE = [(0, "Day 1", 0), (2, "Week 2", 3), (4, "Week 4", 3), (8, "Week 8", 5), (12, "Week 12", 5),
            (16, "Week 16", 5), (24, "Week 24", 7), (36, "Week 36", 7), (52, "Week 52", 7)]
PRIMARY_WEEK = 24


@dataclass
class Signals:
    sfr_site: str = ""           # S1
    sfr_start: date | None = None
    sfr_end: date | None = None  # CAPA: site retrained
    amendment: date | None = None  # S2 (study-wide)
    ae_site: str = ""            # S3
    lag_site: str = ""           # S4
    lag_start: date | None = None


@dataclass
class StudyConfig:
    study_id: str
    start: date
    cut: date
    enrollment_end: date
    countries: list[tuple[str, str, str, int, int]]
    screen_rate: float = 1.35          # screened per site per month
    sfr: float = 0.33
    disc_hazard: float = 0.014         # per subject-month
    missed: float = 0.025
    out_of_window: float = 0.05
    entry_lag_mean: float = 3.0        # days
    pe_collected: float = 0.96
    pd_rate: float = 0.09              # per visit
    icf_dev: float = 0.015             # per consented subject
    ae_rate: float = 0.32              # per post-baseline visit
    sae_median_hours: float = 8.0
    query_rate: float = 1.1            # per entered visit
    query_close_mean: float = 9.0      # days
    signals: Signals = field(default_factory=Signals)


LIVE = StudyConfig("RENAL-PD-301", date(2024, 11, 1), date(2026, 10, 31), date(2026, 8, 31), COUNTRIES,
                   signals=Signals("107", date(2025, 9, 1), date(2026, 6, 1), date(2025, 11, 1), "204", "303",
                                   date(2026, 3, 1)))
HISTORICAL = [  # completed prior studies (Phase I baseline), no signals
    StudyConfig("RENAL-PD-201", date(2018, 1, 1), date(2020, 6, 30), date(2019, 9, 30),
                [("USA", "", "", 10, 101), ("DEU", "", "", 8, 201), ("ESP", "", "", 7, 301)], sfr=0.32),
    StudyConfig("RENAL-PD-202", date(2020, 3, 1), date(2022, 8, 31), date(2021, 12, 31),
                [("USA", "", "", 12, 101), ("DEU", "", "", 8, 201), ("JPN", "", "", 6, 401)], sfr=0.345,
                pd_rate=0.095),
    StudyConfig("RENAL-CKD-203", date(2022, 1, 1), date(2024, 6, 30), date(2023, 10, 31),
                [("USA", "", "", 12, 101), ("ESP", "", "", 6, 301), ("JPN", "", "", 7, 401)], sfr=0.335,
                disc_hazard=0.015),
]


# -- simulation ------------------------------------------------------------------------------------

def _pick(rng: np.random.Generator, items: list, weights: list[float]) -> Any:
    w = np.asarray(weights, float)
    return items[int(rng.choice(len(items), p=w / w.sum()))]


def _day(rng: np.random.Generator, lo: int, hi: int) -> int:
    return int(rng.integers(lo, hi + 1))


def simulate(cfg: StudyConfig, seed: int) -> dict[str, list[dict]]:
    """Record-level tables for one study. Site random effects make the data over-dispersed (phi > 1)."""
    rng = np.random.default_rng(seed)
    sig = cfg.signals
    cut = cfg.cut
    sites, subjects, visits, pds, aes, queries = [], [], [], [], [], []
    seq = {"pd": 0, "ae": 0, "q": 0}

    def next_id(kind: str, prefix: str) -> str:
        seq[kind] += 1
        return f"{prefix}{seq[kind]:05d}"

    for code, _, _, n_sites, first in cfg.countries:
        for k in range(n_sites):
            site_id = str(first + k)
            early = site_id in {sig.sfr_site, sig.ae_site, sig.lag_site}
            activation = cfg.start + timedelta(days=_day(rng, 0, 45 if early else 180))
            eff = {name: float(np.exp(rng.normal(0, sd))) for name, sd in
                   (("screen", 0.30), ("disc", 0.30), ("missed", 0.40), ("oow", 0.40), ("lag", 0.30),
                    ("pd", 0.35), ("icf", 0.50), ("ae", 0.15), ("sae", 0.35), ("query", 0.30), ("close", 0.30),
                    ("pe", 0.50))}
            eff["sf_logit"] = float(rng.normal(0, 0.25))
            if site_id == sig.sfr_site:
                eff["screen"] = 1.8  # S1 happens at a busy screening site
            elif early:
                eff["screen"] = max(eff["screen"], 1.2)
            months_active = max(1.0, (cfg.enrollment_end - activation).days / 30.44)
            # Sites plan from their own feasibility estimate: roughly right on average, noisy per site.
            expected = cfg.screen_rate * eff["screen"] * math.exp(rng.normal(0, 0.2))
            plan = max(3, int(round(expected * months_active * (1 - cfg.sfr) * rng.uniform(0.8, 1.0))))
            sites.append({"site_id": site_id, "site_label": f"Site {site_id}", "country_code": code,
                          "investigator_id": f"PI-{site_id}", "activation_date": activation,
                          "site_type": "Dialysis centre" if rng.random() < 0.6 else "Hospital nephrology unit",
                          "planned_randomized": plan, "_eff": eff})

    for site in sites:
        eff, site_id = site["_eff"], site["site_id"]
        lam = cfg.screen_rate * eff["screen"]
        day = site["activation_date"]
        subject_no = 0
        while True:
            day = day + timedelta(days=max(1, int(round(rng.exponential(30.44 / lam)))))
            if day > cfg.enrollment_end or day > cut:
                break
            subject_no += 1
            subjects.append(_subject(rng, cfg, site, f"{site_id}-{subject_no:03d}", day, visits, pds, aes,
                                     queries, next_id))
    return {"sites": sites, "subjects": subjects, "visits": visits, "pds": pds, "aes": aes, "queries": queries}


def _subject(rng, cfg: StudyConfig, site: dict, subject_id: str, screening: date, visits: list, pds: list,
             aes: list, queries: list, next_id: Callable[[str, str], str]) -> dict:
    sig, cut, eff, site_id = cfg.signals, cfg.cut, site["_eff"], site["site_id"]
    amendment = sig.amendment
    consent = screening - timedelta(days=_day(rng, 0, 7))
    icf = "v2.0" if amendment and consent >= amendment else "v1.0"
    outcome_date = screening + timedelta(days=_day(rng, 5, 28))
    p_sf = 1 / (1 + math.exp(-(math.log(cfg.sfr / (1 - cfg.sfr)) + eff["sf_logit"])))
    forced_egfr = False
    if site_id == sig.sfr_site and sig.sfr_start and sig.sfr_start <= screening < (sig.sfr_end or date.max):
        forced_egfr = rng.random() < 0.60  # eGFR criterion misread: eligible subjects failed on I3
    failed = forced_egfr or rng.random() < p_sf
    row = {"subject_id": subject_id, "site_id": site_id, "consent_date": consent, "icf_version": icf,
           "screening_date": screening, "screening_month": month_start(screening),
           "screening_outcome_date": None, "screening_outcome": "Pending", "screen_fail_reason": "",
           "screen_fail_criterion": "", "randomized": "N", "randomization_date": None, "arm": "",
           "dialysis_modality": "APD" if rng.random() < 0.55 else "CAPD", "subject_status": "In screening",
           "discontinuation_date": None, "discontinuation_reason": "", "completion_date": None,
           "funnel_stage": "Screened"}
    if rng.random() < cfg.icf_dev * eff["icf"] and consent <= cut:
        pds.append(_pd(next_id, subject_id, site_id, "", consent, "Informed consent",
                       ICF_DESCRIPTIONS[_day(rng, 0, 2)], True, True, amendment))
    if outcome_date > cut:
        return row
    row["screening_outcome_date"] = outcome_date
    if failed:
        reason, criterion, _ = SF_REASONS[0] if forced_egfr else _pick(rng, SF_REASONS, [r[2] for r in SF_REASONS])
        row.update(screening_outcome="Screen failure", screen_fail_reason=reason, screen_fail_criterion=criterion,
                   subject_status="Screen failure")
        return row
    rand = outcome_date
    row.update(screening_outcome="Randomized", randomized="Y", randomization_date=rand,
               arm=f"Arm {'A' if rng.random() < 0.5 else 'B'} (blinded)", subject_status="Ongoing",
               funnel_stage="Randomized")
    hazard = cfg.disc_hazard * eff["disc"] / 30.44
    disc = rand + timedelta(days=max(1, int(rng.exponential(1 / hazard))))
    end_of_study = rand + timedelta(weeks=52)
    stop = cut
    if disc < end_of_study and disc <= cut:
        row.update(discontinuation_date=disc, subject_status="Discontinued",
                   discontinuation_reason=_pick(rng, [r[0] for r in DISC_REASONS], [r[1] for r in DISC_REASONS]))
        stop = disc
    previous = rand
    for week, name, window in SCHEDULE:
        target = rand + timedelta(weeks=week)
        if target > stop:
            break
        visit_id = f"{subject_id}-W{week:02d}"
        missed = week > 0 and rng.random() < cfg.missed * eff["missed"]
        if missed and target + timedelta(days=window) > cut:
            break  # window still open at the cut: not yet due
        offset = 0
        if week > 0 and not missed:
            if rng.random() < cfg.out_of_window * eff["oow"]:
                offset = (window + _day(rng, 1, 10)) * (1 if rng.random() < 0.6 else -1)
            else:
                offset = _day(rng, -window, window)
        actual = None if missed else target + timedelta(days=offset)
        if actual and actual > stop:
            break
        status = "Missed" if missed else "Out of window" if abs(offset) > window else "In window"
        lag_mean = cfg.entry_lag_mean * eff["lag"]
        if actual and site_id == sig.lag_site and sig.lag_start and actual >= sig.lag_start:
            lag_mean *= 4  # staff turnover
        lag = int(round(rng.gamma(1.5, lag_mean / 1.5))) if actual else None
        entry = actual + timedelta(days=lag) if actual else None
        if entry and entry > cut:
            entry, lag = None, None
        late = "Y" if actual and ((lag is not None and lag > 5) or (lag is None and (cut - actual).days > 5)) else "N"
        pe = ""
        if week == PRIMARY_WEEK:
            pe = "Y" if actual and rng.random() < 1 - (1 - cfg.pe_collected) * eff["pe"] else "N"
            if pe == "Y":
                row["funnel_stage"] = "Week 24 reached"
        visits.append({"visit_id": visit_id, "subject_id": subject_id, "site_id": site_id, "visit_name": name,
                       "visit_week": week, "target_date": target, "visit_month": month_start(target),
                       "window_days": window, "actual_date": actual,
                       "days_from_target": (actual - target).days if actual else None, "visit_status": status,
                       "ecrf_entry_date": entry, "entry_lag_days": lag, "entered_late": late if actual else "",
                       "crf_pages": int(rng.poisson(8)) + 4, "primary_endpoint_visit": "Y" if week == PRIMARY_WEEK else "N",
                       "primary_endpoint_collected": pe})
        if actual:
            _visit_events(rng, cfg, site, subject_id, visit_id, previous, actual, entry, pds, aes, queries, next_id)
            previous = actual
        if week == 52 and actual:
            row.update(subject_status="Completed", completion_date=actual, funnel_stage="Completed")
    return row


def _pd(next_id, subject_id, site_id, visit_id, when: date, category, description, important, icf, amendment) -> dict:
    period = "Post amendment 2" if amendment and when >= amendment else "Pre amendment 2"
    return {"pd_id": next_id("pd", "PD"), "subject_id": subject_id, "site_id": site_id, "visit_id": visit_id,
            "pd_date": when, "pd_month": month_start(when), "category": category, "description": description,
            "important": "Y" if important else "N", "informed_consent": "Y" if icf else "N",
            "amendment_period": period}


def _visit_events(rng, cfg: StudyConfig, site: dict, subject_id: str, visit_id: str, previous: date, actual: date,
                  entry: date | None, pds: list, aes: list, queries: list, next_id) -> None:
    sig, cut, eff, site_id = cfg.signals, cfg.cut, site["_eff"], site["site_id"]
    for _ in range(rng.poisson(cfg.pd_rate * eff["pd"])):
        category, description, _, p_imp = _pick(rng, PD_CATEGORIES, [c[2] for c in PD_CATEGORIES])
        pds.append(_pd(next_id, subject_id, site_id, visit_id, actual, category, description,
                       rng.random() < p_imp, False, sig.amendment))
    if sig.amendment and actual >= sig.amendment:
        for _ in range(rng.poisson(0.04)):  # S2: new Kt/V sampling procedure misapplied after amendment 2
            pds.append(_pd(next_id, subject_id, site_id, visit_id, actual, "Study procedures",
                           "Kt/V sampling not performed per amendment 2", True, False, sig.amendment))
    if actual > previous:
        rate = cfg.ae_rate * eff["ae"] * (0.3 if site_id == sig.ae_site else 1.0)  # S3: under-reporting
        for _ in range(rng.poisson(rate)):
            soc, pt, _, p_ser = _pick(rng, AE_TERMS, [t[2] for t in AE_TERMS])
            onset = previous + timedelta(days=_day(rng, 1, max(1, (actual - previous).days)))
            serious = rng.random() < p_ser
            awareness = onset + timedelta(days=_day(rng, 0, 2)) if serious else actual
            awareness = min(awareness, actual)
            if serious:
                hours = float(rng.lognormal(math.log(cfg.sae_median_hours * eff["sae"]), 0.9))
            else:
                hours = float((entry - awareness).days * 24) if entry else None
            report = (datetime.combine(awareness, datetime.min.time()) + timedelta(hours=hours)).date() \
                if hours is not None else None
            if report and report > cut:
                report, hours = None, None
            late = ""
            if serious:
                late = "Y" if (hours is not None and hours > 24) or (hours is None and (cut - awareness).days >= 1) else "N"
            aes.append({"ae_id": next_id("ae", "AE"), "subject_id": subject_id, "site_id": site_id,
                        "onset_date": onset, "awareness_date": awareness, "awareness_month": month_start(awareness),
                        "report_date": report, "report_delay_hours": round(hours, 1) if hours is not None else None,
                        "serious": "Y" if serious else "N", "reported_late": late, "soc": soc,
                        "preferred_term": pt, "severity": _pick(rng, ["Mild", "Moderate", "Severe"], [0.5, 0.35, 0.15])
                        if not serious else "Severe", "related": _pick(rng, ["Not related", "Related"], [0.7, 0.3])})
            if serious and late == "Y":
                pds.append(_pd(next_id, subject_id, site_id, "", report or cut, "Safety reporting",
                               "SAE reported more than 24 hours after awareness", True, False, sig.amendment))
    if not entry:
        return
    for _ in range(rng.poisson(cfg.query_rate * eff["query"])):
        opened = entry + timedelta(days=_day(rng, 0, 20))
        if opened > cut:
            continue
        close_mean = cfg.query_close_mean * eff["close"]
        if site_id == sig.lag_site and sig.lag_start and opened >= sig.lag_start:
            close_mean *= 5  # S4: queries are not answered
        closed = opened + timedelta(days=int(round(rng.gamma(1.2, close_mean / 1.2))))
        closed = closed if closed <= cut else None
        age = ((closed or cut) - opened).days
        queries.append({"query_id": next_id("q", "Q"), "subject_id": subject_id, "site_id": site_id,
                        "visit_id": visit_id, "query_type": "Automatic" if rng.random() < 0.6 else "Manual",
                        "opened_date": opened, "opened_month": month_start(opened), "closed_date": closed,
                        "query_status": "Closed" if closed else "Open", "age_days": age,
                        "aged_over_30": "Y" if not closed and age > 30 else "N"})


# -- metrics ---------------------------------------------------------------------------------------

QTLS = [  # (metric_id, name, short, category, numerator, denominator, min_n, story)
    ("QTL-SFR", "Screen failure rate", "SFR", "Enrollment", "Screen failures with an outcome in the period",
     "Screening outcomes (randomized + screen failure) in the period", 20),
    ("QTL-IPD", "Visits with an important protocol deviation", "IPD visits", "Trial conduct",
     "Completed visits with at least one important protocol deviation", "Completed visits", 50),
    ("QTL-DISC", "Early discontinuation rate", "Discontinuation", "Subject safety",
     "Early discontinuations", "Subject-months on study", 100),
    ("QTL-PEM", "Primary endpoint missing", "PE missing", "Data integrity",
     "Week 24 due without a collected primary endpoint (incl. discontinued before Week 24)", "Week 24 due", 10),
    ("QTL-SAE", "SAEs reported > 24 h after awareness", "Late SAE", "Subject safety",
     "SAEs reported more than 24 h after awareness", "SAEs (by awareness date)", 5),
]
KRIS = [  # (metric_id, name, short, category, numerator, denominator, unit, direction, window, kind, min_n)
    ("KRI-01", "Screen failure rate", "Screen fail", "Enrollment", "Screen failures in the last 6 months",
     "Screening outcomes in the last 6 months", "%", "up", "Trailing 6 months", "proportion", 10),
    ("KRI-02", "Protocol deviations per 100 visits", "PD rate", "Trial conduct", "Protocol deviations (all)",
     "Completed visits", "per 100 visits", "up", "Cumulative", "rate", 20),
    ("KRI-03", "Important protocol deviations per 100 visits", "Imp PD rate", "Trial conduct",
     "Important protocol deviations", "Completed visits", "per 100 visits", "up", "Cumulative", "rate", 20),
    ("KRI-04", "Early discontinuations per 100 subject-months", "Discontinuation", "Subject safety",
     "Early discontinuations", "Subject-months on study", "per 100 subject-months", "up", "Cumulative", "rate", 30),
    ("KRI-05", "SAEs reported > 24 h", "Late SAE", "Subject safety", "SAEs reported more than 24 h after awareness",
     "SAEs", "%", "up", "Cumulative", "proportion", 5),
    ("KRI-06", "AEs per 100 post-baseline visits (under-reporting)", "AE rate", "Subject safety",
     "Adverse events", "Completed post-baseline visits", "per 100 visits", "down", "Cumulative", "rate", 20),
    ("KRI-07", "Queries per 100 entered visits", "Query rate", "Data integrity", "Queries opened",
     "Visits entered in the eCRF", "per 100 visits", "up", "Cumulative", "rate", 20),
    ("KRI-08", "Open queries older than 30 days", "Query aging", "Data integrity",
     "Open queries older than 30 days at month end", "Open queries at month end", "%", "up", "Snapshot",
     "proportion", 5),
    ("KRI-09", "Visits entered > 5 days after the visit", "Entry lag", "Data integrity",
     "Visits entered more than 5 days after the visit (or still not entered after 5 days)",
     "Completed visits in the last 3 months", "%", "up", "Trailing 3 months", "proportion", 10),
    ("KRI-10", "Missed or out-of-window visits", "Missed/OOW", "Trial conduct",
     "Missed + out-of-window visits", "Post-baseline visits due", "%", "up", "Cumulative", "proportion", 20),
    ("KRI-11", "Enrollment vs plan", "Enroll vs plan", "Enrollment", "Randomized to date",
     "Planned randomized to date", "ratio", "down", "Cumulative", "plan", 3),
    ("KRI-12", "Subjects with an informed consent deviation", "ICF dev", "Trial conduct",
     "Subjects with at least one informed consent deviation", "Subjects consented", "%", "up", "Cumulative",
     "proportion", 10),
    ("KRI-13", "Primary endpoint missing", "PE missing", "Data integrity",
     "Week 24 due without a collected primary endpoint", "Week 24 due", "%", "up", "Cumulative", "proportion", 5),
]
METHOD_RATIONALE = {
    "Study QTL": "Judged against what comparable completed studies achieved: the baseline is frozen before the study "
                 "starts so the limits cannot drift toward the study's own problems; two warnings in a row escalate "
                 "to action, and the EWMA shows slow drifts early.",
    "proportion": "Sites differ for real, so each site is compared with the spread of the other sites; leaving the "
                  "site out stops a bad site from hiding inside its own reference.",
    "rate": "Counts per exposure follow a Poisson model, switching to negative binomial when sites are "
            "over-dispersed, so genuine site-to-site variation is not flagged as a signal.",
    "plan": "Operational target from the site enrollment plan; not a statistical limit.",
}


def _d(value: Any) -> date | None:
    return value if isinstance(value, date) else None


def _subject_months(subjects: list[dict], cut: date, start: date, end: date) -> float:
    """Subject-months on study within [start, end]."""
    total = 0.0
    for s in subjects:
        rand = _d(s["randomization_date"])
        if not rand:
            continue
        stop = _d(s["discontinuation_date"]) or _d(s["completion_date"]) or cut
        a, b = max(rand, start), min(stop, end, cut)
        if b >= a:
            total += ((b - a).days + 1) / 30.44
    return total


def _week24(subjects: list[dict], visits_by_subject: dict[str, list[dict]], cut: date) -> list[tuple[str, date, bool]]:
    """(site, week-24 target date, missing) for randomized subjects whose Week 24 was due by the cut."""
    out = []
    for s in subjects:
        rand = _d(s["randomization_date"])
        if not rand:
            continue
        target = rand + timedelta(weeks=PRIMARY_WEEK)
        if target + timedelta(days=7) > cut:
            continue
        collected = any(v["visit_week"] == PRIMARY_WEEK and v["primary_endpoint_collected"] == "Y"
                        for v in visits_by_subject.get(s["subject_id"], []))
        out.append((s["site_id"], target, not collected))
    return out


def qtl_points(sim: dict[str, list[dict]], cfg: StudyConfig) -> dict[str, list[tuple[date, int, int]]]:
    """Monthly (month, x, n) for each study QTL."""
    cut = cfg.cut
    months = month_list(cfg.start, cut)
    subjects, visits, pds, aes = sim["subjects"], sim["visits"], sim["pds"], sim["aes"]
    by_subject: dict[str, list[dict]] = {}
    for v in visits:
        by_subject.setdefault(v["subject_id"], []).append(v)
    ipd_visits = {p["visit_id"] for p in pds if p["important"] == "Y" and p["visit_id"]}
    week24 = _week24(subjects, by_subject, cut)
    out: dict[str, list[tuple[date, int, int]]] = {q[0]: [] for q in QTLS}
    for m in months:
        e = month_end(m)
        concluded = [s for s in subjects if _d(s["screening_outcome_date"]) and m <= s["screening_outcome_date"] <= e]
        out["QTL-SFR"].append((m, sum(s["screening_outcome"] == "Screen failure" for s in concluded), len(concluded)))
        done = [v for v in visits if v["actual_date"] and m <= v["actual_date"] <= e]
        out["QTL-IPD"].append((m, sum(v["visit_id"] in ipd_visits for v in done), len(done)))
        disc = sum(1 for s in subjects if _d(s["discontinuation_date"]) and m <= s["discontinuation_date"] <= e)
        out["QTL-DISC"].append((m, disc, int(round(_subject_months(subjects, cut, m, e)))))
        due = [w for w in week24 if m <= w[1] <= e]
        out["QTL-PEM"].append((m, sum(w[2] for w in due), len(due)))
        saes = [a for a in aes if a["serious"] == "Y" and m <= a["awareness_date"] <= e]
        out["QTL-SAE"].append((m, sum(a["reported_late"] == "Y" for a in saes), len(saes)))
    return out


def _level_score(level: str) -> int:
    return {st.OK: 0, st.WARNING: 1, st.ACTION: 2, st.INSUFFICIENT: -1,
            st.GREEN: 0, st.AMBER: 1, st.RED: 2, "Insufficient": -1}[level]


def phase1(history: dict[str, dict[str, list[tuple[date, int, int]]]]) -> tuple[list[dict], list[dict], dict]:
    """Historical rows, baseline rows and the fitted parameters per QTL (frozen Phase I)."""
    hist_rows, base_rows, params = [], [], {}
    for metric_id, *_rest, min_n in QTLS:
        xs, ns = [], []
        for study_id, series in history.items():
            for i, (_, x, n) in enumerate(series[metric_id], start=1):
                used = n >= min_n
                hist_rows.append({"historical_study_id": study_id, "metric_id": metric_id, "study_month_index": i,
                                  "x": x, "n": n, "rate_pct": round(100 * x / n, 3) if n else None,
                                  "used_in_baseline": "Y" if used else "N"})
                if used:
                    xs.append(x)
                    ns.append(n)
        f = st.fit(xs, ns)
        params[metric_id] = f
        base_rows.append({"study_id": LIVE.study_id, "metric_id": metric_id, "points": f["months"],
                          "baseline_pct": round(100 * f["m"], 3), "phi": round(f["phi"], 3),
                          "phi_ci_low": round(f["phi_ci95"][0], 3), "phi_ci_high": round(f["phi_ci95"][1], 3),
                          "p_overdispersion": round(f["p_overdispersion"], 5), "rho": round(f["rho"], 6),
                          "se_baseline_pct": round(100 * f["se_m"], 3),
                          "drift_p": _round(st.trend_p(xs, ns, f["m"], f["phi"]), 4),
                          "baseline_months_note": f"{f['months']} study-months from {len(history)} completed prior "
                                                  f"studies with n >= {min_n}; frozen before the live study."})
    return hist_rows, base_rows, params


def _round(v: float | None, k: int) -> float | None:
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(v, k)


def qtl_results(points: dict[str, list[tuple[date, int, int]]], params: dict, cut: date) -> list[dict]:
    rows = []
    latest = month_start(cut)
    for metric_id, *_rest, min_n in QTLS:
        f = params[metric_id]
        m, rho, phi = f["m"], f["rho"], f["phi"]
        monthly = points[metric_id]
        cumulative, cx, cn = [], 0, 0
        for month, x, n in monthly:
            cx, cn = cx + x, cn + n
            cumulative.append((month, cx, cn))
        ew = st.ewma([(x, n) for _, x, n in monthly], m, phi, PROFILE.ewma_lambda)
        for series, pts in (("Monthly", monthly), ("Cumulative", cumulative)):
            previous = None
            for i, (month, x, n) in enumerate(pts):
                # Consecutive cumulative points share data, so "two warnings in a row" applies to Monthly only.
                s = st.status(x, n, m, rho, PROFILE, st.UP, min_n, previous if series == "Monthly" else None)
                previous = s["level"] if s["level"] != st.INSUFFICIENT else previous
                warn = st.limit_count(n, m, rho, PROFILE.warning_tail, st.UP) if n else None
                act = st.limit_count(n, m, rho, PROFILE.action_tail, st.UP) if n else None
                e = ew[i] if series == "Monthly" else None
                rate = 100 * x / n if n else None
                rows.append({
                    "study_id": LIVE.study_id, "metric_id": metric_id, "month": month, "series": series, "x": x,
                    "n": n, "rate_pct": _round(rate, 3), "baseline_pct": round(100 * m, 3),
                    "ratio_to_baseline": _round(rate / (100 * m), 3) if rate is not None else None,
                    "warning_limit_pct": _round(100 * warn / n, 3) if warn is not None else None,
                    "action_limit_pct": _round(100 * act / n, 3) if act is not None else None,
                    "tail_p": _round(s["tail"], 6), "status": s["level"], "status_rule": s["rule"],
                    "status_score": _level_score(s["level"]),
                    "ewma_pct": _round(100 * e["z"], 3) if e and e["z"] is not None else None,
                    "ewma_limit2_pct": _round(100 * e["ucl2"], 3) if e and e["z"] is not None else None,
                    "ewma_limit3_pct": _round(100 * e["ucl3"], 3) if e and e["z"] is not None else None,
                    "ewma_signal": ("Y" if e["z"] > e["ucl2"] else "N") if e and e["z"] is not None else "",
                    "is_latest": "Y" if month == latest else "N"})
    return rows


def kri_inputs(sim: dict[str, list[dict]], cfg: StudyConfig, plan: dict[str, list[tuple[date, float]]]
               ) -> dict[str, dict[date, dict[str, tuple[float, float]]]]:
    """KRI -> month -> site -> (numerator, denominator) in the KRI window."""
    cut = cfg.cut
    months = month_list(cfg.start, cut)
    site_ids = [s["site_id"] for s in sim["sites"]]
    by_site = {k: {s: [] for s in site_ids} for k in ("subjects", "visits", "pds", "aes", "queries")}
    for kind in by_site:
        for row in sim[kind]:
            by_site[kind][row["site_id"]].append(row)
    out: dict[str, dict[date, dict[str, tuple[float, float]]]] = {k[0]: {} for k in KRIS}
    for site in site_ids:
        subjects, visits = by_site["subjects"][site], by_site["visits"][site]
        pds, aes, queries = by_site["pds"][site], by_site["aes"][site], by_site["queries"][site]
        by_subject: dict[str, list[dict]] = {}
        for v in visits:
            by_subject.setdefault(v["subject_id"], []).append(v)
        week24 = _week24(subjects, by_subject, cut)
        icf_subjects = {p["subject_id"]: p["pd_date"] for p in pds if p["informed_consent"] == "Y"}
        for m in months:
            e = month_end(m)
            done = [v for v in visits if v["actual_date"] and v["actual_date"] <= e]
            w6 = add_months(m, -5)
            recent_sc = [s for s in subjects if _d(s["screening_outcome_date"]) and w6 <= s["screening_outcome_date"] <= e]
            vals = {
                "KRI-01": (sum(s["screening_outcome"] == "Screen failure" for s in recent_sc), len(recent_sc)),
                "KRI-02": (sum(p["pd_date"] <= e for p in pds), len(done)),
                "KRI-03": (sum(p["pd_date"] <= e and p["important"] == "Y" for p in pds), len(done)),
                "KRI-04": (sum(1 for s in subjects if _d(s["discontinuation_date"]) and s["discontinuation_date"] <= e),
                           _subject_months(subjects, cut, cfg.start, e)),
                "KRI-05": (sum(a["serious"] == "Y" and a["reported_late"] == "Y" and a["awareness_date"] <= e
                               and _late_by(a, e) for a in aes),
                           sum(a["serious"] == "Y" and a["awareness_date"] <= e for a in aes)),
                "KRI-06": (sum(a["awareness_date"] <= e for a in aes),
                           sum(1 for v in done if v["visit_week"] > 0)),
                "KRI-07": (sum(q["opened_date"] <= e for q in queries),
                           sum(1 for v in visits if v["ecrf_entry_date"] and v["ecrf_entry_date"] <= e)),
            }
            open_q = [q for q in queries if q["opened_date"] <= e and (not q["closed_date"] or q["closed_date"] > e)]
            vals["KRI-08"] = (sum((e - q["opened_date"]).days > 30 for q in open_q), len(open_q))
            w0 = add_months(m, -2)
            recent = [v for v in done if v["actual_date"] >= w0 and (e - v["actual_date"]).days > 5]
            vals["KRI-09"] = (sum(_entered_late_by(v, e) for v in recent), len(recent))
            due = [v for v in visits if v["visit_week"] > 0 and v["target_date"] + timedelta(days=v["window_days"]) <= e]
            vals["KRI-10"] = (sum(v["visit_status"] != "In window" and _status_known_by(v, e) for v in due), len(due))
            planned = next((p for mm, p in plan[site] if mm == m), 0.0)
            vals["KRI-11"] = (sum(1 for s in subjects if _d(s["randomization_date"]) and s["randomization_date"] <= e),
                              planned)
            consented = [s for s in subjects if s["consent_date"] <= e]
            vals["KRI-12"] = (sum(1 for s in consented if s["subject_id"] in icf_subjects
                                  and icf_subjects[s["subject_id"]] <= e), len(consented))
            due24 = [w for w in week24 if w[1] + timedelta(days=7) <= e]
            vals["KRI-13"] = (sum(w[2] for w in due24), len(due24))
            for kri, value in vals.items():
                out[kri].setdefault(m, {})[site] = value
    return out


def _late_by(ae: dict, e: date) -> bool:
    """Late SAE as known at month end e."""
    if ae["report_date"] and ae["report_date"] <= e:
        return ae["report_delay_hours"] is not None and ae["report_delay_hours"] > 24
    return (e - ae["awareness_date"]).days >= 1


def _entered_late_by(v: dict, e: date) -> bool:
    if v["ecrf_entry_date"] and v["ecrf_entry_date"] <= e:
        return v["entry_lag_days"] > 5
    return True  # still not entered more than 5 days after the visit


def _status_known_by(v: dict, e: date) -> bool:
    return v["visit_status"] == "Missed" or (v["actual_date"] is not None and v["actual_date"] <= e)


def kri_results(inputs: dict, months: list[date], site_ids: list[str], cut: date) -> list[dict]:
    rows = []
    latest = month_start(cut)
    for metric_id, _, _, _, _, _, unit, direction, _, kind, min_n in KRIS:
        scale = 100.0 if unit != "ratio" else 1.0
        for m in months:
            values = inputs[metric_id][m]
            month_rows = []
            for site in site_ids:
                num, den = values[site]
                row = {"site_id": site, "metric_id": metric_id, "month": m, "numerator": round(num, 2),
                       "denominator": round(den, 2), "site_value": None, "reference_value": None,
                       "expected": None, "observed_to_expected": None, "z_score": None, "tail_p": None,
                       "q_value": None, "rag": "Insufficient", "rag_score": -1,
                       "is_latest": "Y" if m == latest else "N"}
                if den >= min_n:
                    others = [values[o] for o in site_ids if o != site and values[o][1] >= min_n]
                    row["site_value"] = round(scale * num / den, 3)
                    if kind == "plan":
                        ratio = num / den
                        row["rag"] = st.RED if ratio < 0.6 else st.AMBER if ratio < 0.8 else st.GREEN
                        tot = sum(o[1] for o in others)
                        row["reference_value"] = round(sum(o[0] for o in others) / tot, 3) if tot else None
                        row["expected"], row["observed_to_expected"] = round(den, 2), round(ratio, 3)
                    else:
                        fn = st.site_proportion if kind == "proportion" else st.site_rate
                        r = fn(int(round(num)), den, [int(round(o[0])) for o in others], [o[1] for o in others],
                               direction)
                        if r["tail"] is not None:
                            row.update(reference_value=_round(scale * r["reference"], 3),
                                       expected=_round(r["expected"], 3),
                                       observed_to_expected=_round(num / r["expected"], 3) if r["expected"] else None,
                                       z_score=_round(r["z"], 3), tail_p=_round(r["tail"], 6),
                                       rag=st.rag(r["tail"], PROFILE))
                    row["rag_score"] = _level_score(row["rag"])
                month_rows.append(row)
            tested = [r for r in month_rows if r["tail_p"] is not None]
            for r, q in zip(tested, st.bh([r["tail_p"] for r in tested])):
                r["q_value"] = round(q, 6)
            rows += month_rows
    return rows


# -- assembling the tables -------------------------------------------------------------------------

def _plan(sim: dict, cfg: StudyConfig) -> dict[str, list[tuple[date, float]]]:
    """Planned cumulative randomized per site and month: linear from activation to the enrollment end."""
    out = {}
    for s in sim["sites"]:
        act, end = s["activation_date"], cfg.enrollment_end
        span = max(1, (end - act).days)
        rows = []
        for m in month_list(cfg.start, cfg.cut):
            e = month_end(m)
            frac = 0.0 if e < act else min(1.0, (e - act).days / span)
            rows.append((m, round(s["planned_randomized"] * frac, 2)))
        out[s["site_id"]] = rows
    return out


def build(seed: int) -> dict[str, list[dict]]:
    cfg = LIVE
    sim = simulate(cfg, seed)
    history = {h.study_id: qtl_points(simulate(h, seed + 1000 * (i + 1)), h) for i, h in enumerate(HISTORICAL)}
    hist_rows, base_rows, params = phase1(history)
    months = month_list(cfg.start, cfg.cut)
    plan = _plan(sim, cfg)
    site_ids = [s["site_id"] for s in sim["sites"]]
    qtl_rows = qtl_results(qtl_points(sim, cfg), params, cfg.cut)
    kri_rows = kri_results(kri_inputs(sim, cfg, plan), months, site_ids, cfg.cut)

    tables: dict[str, list[dict]] = {}
    tables["dim_study"] = [{"study_id": cfg.study_id, "study_title": "Investigational PD solution vs standard of care "
                            "in adults on peritoneal dialysis (FICTITIOUS)", "phase": "Phase 3",
                            "therapeutic_area": "Renal care", "indication": "End-stage kidney disease on peritoneal "
                            "dialysis", "first_patient_in": min(s["screening_date"] for s in sim["subjects"]),
                            "data_cut": cfg.cut, "protocol_amendment_2": cfg.signals.amendment,
                            "planned_randomized": sum(s["planned_randomized"] for s in sim["sites"]),
                            "synthetic": "SYNTHETIC"}]
    tables["dim_country"] = [{"country_code": c, "country": n, "region": r} for c, n, r, _, _ in cfg.countries]
    tables["dim_site"] = [{k: v for k, v in s.items() if not k.startswith("_")} for s in sim["sites"]]
    tables["dim_month"] = [{"month": m, "month_label": m.strftime("%b %Y"), "month_index": i + 1,
                            "month_end": month_end(m), "is_latest": "Y" if i == len(months) - 1 else "N"}
                           for i, m in enumerate(months)]
    metric_rows = []
    for metric_id, name, short, category, num, den, min_n in QTLS:
        metric_rows.append({"metric_id": metric_id, "level": "Study QTL", "metric_name": name, "short_name": short,
                            "rbqm_category": category, "numerator": num, "denominator": den, "unit": "%",
                            "direction": "up", "window": "Monthly and cumulative",
                            "method": "Beta-binomial vs frozen historical baseline (exact one-sided tail)",
                            "min_denominator": min_n, "warning_rule": "Upper tail < 0.05",
                            "action_rule": "Upper tail < 0.005, or two consecutive warnings",
                            "method_rationale": METHOD_RATIONALE["Study QTL"]})
    for metric_id, name, short, category, num, den, unit, direction, window, kind, min_n in KRIS:
        method = {"proportion": "Beta-binomial funnel vs the other sites (leave-one-out)",
                  "rate": "Poisson / negative-binomial funnel vs the other sites (leave-one-out)",
                  "plan": "Fixed thresholds on actual / plan"}[kind]
        side = "Upper" if direction == "up" else "Lower"
        metric_rows.append({"metric_id": metric_id, "level": "Site KRI", "metric_name": name, "short_name": short,
                            "rbqm_category": category, "numerator": num, "denominator": den, "unit": unit,
                            "direction": direction, "window": window, "method": method, "min_denominator": min_n,
                            "warning_rule": "Ratio < 0.8" if kind == "plan" else f"{side} tail < 0.05 (Amber)",
                            "action_rule": "Ratio < 0.6" if kind == "plan" else f"{side} tail < 0.005 (Red)",
                            "method_rationale": METHOD_RATIONALE[kind]})
    tables["dim_metric"] = metric_rows
    tables["subjects"] = sim["subjects"]
    tables["visits"] = sim["visits"]
    tables["protocol_deviations"] = sorted(sim["pds"], key=lambda r: r["pd_id"])
    tables["adverse_events"] = sim["aes"]
    tables["queries"] = sim["queries"]
    tables["enrollment_tracking"] = _tracking(sim, plan, months)
    tables["historical_qtl_monthly"] = hist_rows
    tables["qtl_baseline"] = base_rows
    tables["qtl_monthly"] = qtl_rows
    tables["kri_site_monthly"] = kri_rows
    tables["site_risk_summary"] = _risk(kri_rows, site_ids, month_start(cfg.cut))
    tables["signals_answer_key"] = _answer_key(cfg)
    tables["signal_detection"] = _detection(cfg, qtl_rows, kri_rows)
    return tables


def _tracking(sim: dict, plan: dict, months: list[date]) -> list[dict]:
    rows = []
    for s in sim["sites"]:
        site = s["site_id"]
        subs = [x for x in sim["subjects"] if x["site_id"] == site]
        cum = 0
        for m, planned in plan[site]:
            e = month_end(m)
            rand = sum(1 for x in subs if _d(x["randomization_date"]) and m <= x["randomization_date"] <= e)
            cum += rand
            rows.append({"site_id": site, "month": m,
                         "screened": sum(1 for x in subs if m <= x["screening_date"] <= e), "randomized": rand,
                         "planned_randomized_cum": planned, "actual_randomized_cum": cum,
                         "actual_vs_plan": round(cum / planned, 3) if planned >= 1 else None})
    return rows


def _risk(kri_rows: list[dict], site_ids: list[str], latest: date) -> list[dict]:
    rows = []
    for site in site_ids:
        cur = [r for r in kri_rows if r["site_id"] == site and r["month"] == latest]
        red = sum(r["rag"] == st.RED for r in cur)
        amber = sum(r["rag"] == st.AMBER for r in cur)
        tested = [r for r in cur if r["tail_p"] is not None]
        top = min(tested, key=lambda r: r["tail_p"])["metric_id"] if tested else ""
        rows.append({"site_id": site, "red_kris": red, "amber_kris": amber, "risk_score": 3 * red + amber,
                     "overall_rag": st.RED if red else st.AMBER if amber else st.GREEN, "top_kri": top})
    for rank, row in enumerate(sorted(rows, key=lambda r: (-r["risk_score"], r["site_id"])), start=1):
        row["risk_rank"] = rank
    return rows


SIGNAL_DEFS = [  # (id, name, scope, site attr, start attr, mechanism, effect, metrics, story)
    ("S1", "Rising screen failure rate at one site", "Site", "sfr_site", "sfr_start",
     "Extra screen failures on inclusion criterion I3 (eGFR) from the start month until the site is retrained "
     "(CAPA effective 2026-06-01, after the Red flag)",
     "60% of otherwise eligible subjects fail on I3 (site screen failure rate ~33% -> ~73%)", "KRI-01",
     "A new sub-investigator misreads the eGFR inclusion range; eligible subjects are screen-failed."),
    ("S2", "Important deviations rise after protocol amendment 2", "Study", "", "amendment",
     "Extra important 'Kt/V sampling not performed per amendment 2' deviations at every site",
     "+0.04 important deviations per visit (~2.5x the historical rate)", "QTL-IPD,KRI-03",
     "Amendment 2 changes the Kt/V sampling procedure; sites are not retrained in time."),
    ("S3", "AE under-reporting at one site", "Site", "ae_site", "",
     "AE rate multiplied by 0.3 for the whole study", "AE rate ~70% below the other sites", "KRI-06",
     "The site records only AEs that lead to a hospital visit."),
    ("S4", "Data entry lag and ageing queries at one site", "Site", "lag_site", "lag_start",
     "Mean eCRF entry lag x4 and query closure time x5 from the start month",
     "Entry lag ~3 -> ~12 days; query closure ~9 -> ~45 days", "KRI-09,KRI-08",
     "The study coordinator leaves; the backlog grows until a replacement is trained."),
]


def _signal_site_start(cfg: StudyConfig, site_attr: str, start_attr: str) -> tuple[str, date]:
    sig = cfg.signals
    site = getattr(sig, site_attr) if site_attr else ""
    start = getattr(sig, start_attr) if start_attr else cfg.start
    return site, month_start(start)


def _answer_key(cfg: StudyConfig) -> list[dict]:
    rows = []
    for sid, name, scope, site_attr, start_attr, mech, effect, metrics, story in SIGNAL_DEFS:
        site, start = _signal_site_start(cfg, site_attr, start_attr)
        rows.append({"signal_id": sid, "signal_name": name, "scope": scope, "site_id": site, "start_month": start,
                     "mechanism": mech, "effect_size": effect, "expected_metrics": metrics, "story": story})
    return rows


def _detection(cfg: StudyConfig, qtl_rows: list[dict], kri_rows: list[dict]) -> list[dict]:
    rows = []
    latest = month_start(cfg.cut)
    for sid, name, _, site_attr, start_attr, _, _, metrics, _ in SIGNAL_DEFS:
        site, start = _signal_site_start(cfg, site_attr, start_attr)
        for metric in metrics.split(","):
            if metric.startswith("QTL"):
                series = [r for r in qtl_rows if r["metric_id"] == metric and r["series"] == "Monthly"]
                cand = [(r["month"], r["status_score"]) for r in series]
                evaluated_site = ""
                status_at = {r["month"]: r["status"] for r in series}
            else:
                evaluated_site = site
                if not site:  # study-wide signal on a site KRI: count the sites that flag
                    continue
                series = [r for r in kri_rows if r["metric_id"] == metric and r["site_id"] == site]
                cand = [(r["month"], r["rag_score"]) for r in series]
                status_at = {r["month"]: r["rag"] for r in series}
            flag = next((m for m, s in cand if m >= start and s >= 1), None)
            action = next((m for m, s in cand if m >= start and s >= 2), None)
            rows.append({"signal_id": sid, "signal_name": name, "metric_id": metric, "site_id": evaluated_site,
                         "start_month": start, "first_flag_month": flag, "first_action_month": action,
                         "months_to_flag": months_between(start, flag) if flag else None,
                         "months_to_action": months_between(start, action) if action else None,
                         "detected": "Y" if flag else "N", "latest_status": status_at.get(latest, "")})
    return rows


# -- output ----------------------------------------------------------------------------------------

def _fmt(value: Any, kind: str) -> str:
    if value is None or value == "":
        return ""
    if kind == "date":
        return value.isoformat()
    if kind == "double":
        return f"{float(value):.6g}" if abs(float(value)) < 1e15 else str(value)
    return str(value)


def to_csv(table: str, rows: list[dict]) -> str:
    cols, kinds = columns(table), types(table)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(cols)
    for row in rows:
        writer.writerow([_fmt(row.get(c), kinds[c]) for c in cols])
    return buf.getvalue()


def render(tables: dict[str, list[dict]]) -> dict[str, str]:
    missing = set(TABLES) - set(tables)
    if missing:
        raise RuntimeError(f"tables not built: {sorted(missing)}")
    return {name: to_csv(name, tables[name]) for name in TABLES}


def dictionary_rows() -> list[dict]:
    return [{"table": t, "table_group": spec["group"], "grain": spec["grain"], "column": c, "type": k,
             "description": d} for t, spec in TABLES.items() for c, k, d in spec["columns"]]


def dictionary_md(tables: dict[str, list[dict]]) -> str:
    lines = ["# Data dictionary (SYNTHETIC DATA)", "",
             "Generated by `generate.py` from `schema.py`. Dates are ISO `yyyy-mm-dd`; flags are `Y` / `N`; "
             "blank = not applicable / not yet known at the data cut.", ""]
    for t, spec in TABLES.items():
        lines += [f"## `{t}.csv`", "", f"{spec['group']}. {spec['grain']}. Rows: {len(tables[t]):,}.", "",
                  "| Column | Type | Description |", "|---|---|---|"]
        lines += [f"| `{c}` | {k} | {d} |" for c, k, d in spec["columns"]]
        lines.append("")
    lines += ["## Metric definitions", "", "| ID | Level | Name | Numerator / denominator | Unit | Risk side | "
              "Window | Method | Warning / Amber | Action / Red |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in tables["dim_metric"]:
        lines.append(f"| {r['metric_id']} | {r['level']} | {r['metric_name']} | {r['numerator']} / "
                     f"{r['denominator']} | {r['unit']} | {r['direction']} | {r['window']} | {r['method']} | "
                     f"{r['warning_rule']} | {r['action_rule']} |")
    return "\n".join(lines) + "\n"


def summary(tables: dict[str, list[dict]]) -> dict[str, Any]:
    latest = [r for r in tables["qtl_monthly"] if r["is_latest"] == "Y"]
    signal_pairs = {(r["site_id"], m) for r in tables["signals_answer_key"] if r["site_id"]
                    for m in r["expected_metrics"].split(",")}
    tested = [r for r in tables["kri_site_monthly"] if r["rag_score"] >= 0]
    clean = [r for r in tested if (r["site_id"], r["metric_id"]) not in signal_pairs]
    return {
        "subjects_screened": len(tables["subjects"]),
        "subjects_randomized": sum(s["randomized"] == "Y" for s in tables["subjects"]),
        "qtl_status_at_cut": {f"{r['metric_id']} ({r['series']})": r["status"] for r in latest},
        "signals_detected": {f"{r['signal_id']} {r['metric_id']}": (r["first_flag_month"].isoformat()
                                                                    if r["first_flag_month"] else "not detected")
                             for r in tables["signal_detection"]},
        "site_kri_flag_rate_outside_signals": {
            "evaluations": len(clean),
            "amber_or_red_pct": round(100 * sum(r["rag_score"] >= 1 for r in clean) / len(clean), 2) if clean else None,
            "red_pct": round(100 * sum(r["rag_score"] == 2 for r in clean) / len(clean), 2) if clean else None,
            "note": "Non-signal site-KRI-months flagged. Includes the study-wide amendment effect on KRI-03 and "
                    "real site-to-site differences from the site random effects.",
        },
    }


def write(out: Path, seed: int, with_pbip: bool) -> dict[str, Any]:
    tables = build(seed)
    texts = render(tables)
    data = out / "data"
    data.mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        (data / f"{name}.csv").write_text(text, encoding="utf-8", newline="")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["table", "table_group", "grain", "column", "type", "description"],
                       lineterminator="\n")
    w.writeheader()
    w.writerows(dictionary_rows())
    (out / "data_dictionary.csv").write_text(buf.getvalue(), encoding="utf-8", newline="")
    (out / "data_dictionary.md").write_text(dictionary_md(tables), encoding="utf-8")
    manifest = {
        "synthetic": True,
        "notice": "SYNTHETIC DATA generated for an RBQM demonstration. No real study, site, subject or person.",
        "study_id": LIVE.study_id, "data_cut": LIVE.cut.isoformat(), "seed": seed,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generator": "generate.py", "statistics": "rbqm_stats.py",
        "row_counts": {name: len(rows) for name, rows in tables.items()},
        "csv_sha256": {name: hashlib.sha256(text.encode("utf-8")).hexdigest() for name, text in texts.items()},
        "summary": summary(tables),
    }
    if with_pbip:
        import pbip_writer
        manifest["pbip"] = pbip_writer.write_pbip(out / "case_studies" / "example" / "pbip")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str) + "\n", encoding="utf-8")
    return manifest


# -- checks ----------------------------------------------------------------------------------------

def check(out: Path, seed: int) -> list[str]:
    """Problems found (empty = all good)."""
    problems: list[str] = []
    tables = build(seed)
    texts = render(tables)
    for name, text in texts.items():
        path = out / "data" / f"{name}.csv"
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            problems.append(f"determinism: {name}.csv differs from a fresh build with seed {seed}")
    keys = {(t, c): {str(r[c]) for r in tables[t]} for t, c in
            [("dim_site", "site_id"), ("dim_country", "country_code"), ("dim_month", "month"),
             ("dim_metric", "metric_id")]}
    for table, col, dim, dim_col in RELATIONSHIPS:
        ref = {_fmt(v, "date") if isinstance(v, date) else str(v) for v in keys[(dim, dim_col)]} \
            if dim_col != "month" else {r["month"] for r in tables["dim_month"]}
        bad = [r[col] for r in tables[table] if r.get(col) not in (None, "") and
               (r[col] not in ref if dim_col == "month" else str(r[col]) not in ref)]
        if bad:
            problems.append(f"keys: {len(bad)} {table}.{col} value(s) not in {dim}.{dim_col}")
    for table, col in [("dim_site", "site_id"), ("dim_month", "month"), ("dim_metric", "metric_id"),
                       ("subjects", "subject_id"), ("visits", "visit_id"), ("protocol_deviations", "pd_id"),
                       ("adverse_events", "ae_id"), ("queries", "query_id")]:
        values = [r[col] for r in tables[table]]
        if len(values) != len(set(values)):
            problems.append(f"keys: {table}.{col} is not unique")
    cut = LIVE.cut
    for table, spec in TABLES.items():
        for c, kind, _ in spec["columns"]:
            if kind == "date" and table not in ("historical_qtl_monthly",):
                late = [r for r in tables[table] if isinstance(r.get(c), date) and r[c] > cut and c != "month_end"]
                if late:
                    problems.append(f"dates: {len(late)} {table}.{c} after the data cut")
    for v in tables["visits"]:
        if v["ecrf_entry_date"] and v["ecrf_entry_date"] < v["actual_date"]:
            problems.append(f"dates: visit {v['visit_id']} entered before it happened")
            break
    for a in tables["adverse_events"]:
        if a["report_date"] and a["report_date"] < a["awareness_date"] or a["awareness_date"] < a["onset_date"]:
            problems.append(f"dates: AE {a['ae_id']} report/awareness/onset out of order")
            break
    for q in tables["queries"]:
        if q["closed_date"] and q["closed_date"] < q["opened_date"]:
            problems.append(f"dates: query {q['query_id']} closed before it opened")
            break
    for r in tables["qtl_monthly"] + tables["kri_site_monthly"]:
        if r.get("tail_p") is not None and not 0 <= r["tail_p"] <= 1:
            problems.append("results: tail probability out of [0, 1]")
            break
    # Independent recount of two results from the record tables.
    subs = tables["subjects"]
    for r in (r for r in tables["qtl_monthly"] if r["metric_id"] == "QTL-SFR" and r["series"] == "Monthly"):
        e = month_end(r["month"])
        done = [s for s in subs if s["screening_outcome_date"] and r["month"] <= s["screening_outcome_date"] <= e]
        if (r["x"], r["n"]) != (sum(s["screen_fail_reason"] != "" for s in done), len(done)):
            problems.append(f"results: QTL-SFR {r['month']} does not match the subjects table")
            break
    for r in (r for r in tables["kri_site_monthly"] if r["metric_id"] == "KRI-02" and r["is_latest"] == "Y"):
        pds = sum(p["site_id"] == r["site_id"] for p in tables["protocol_deviations"])
        if pds != r["numerator"]:
            problems.append(f"results: KRI-02 site {r['site_id']} numerator does not match protocol_deviations")
            break
    pbip = out / "case_studies" / "example" / "pbip"
    if pbip.is_dir():
        import pbip_writer
        problems += pbip_writer.check_pbip(pbip)
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--seed", type=int, default=301)
    parser.add_argument("--out", type=Path, default=HERE)
    parser.add_argument("--check", action="store_true", help="verify the files in --out instead of writing")
    parser.add_argument("--no-pbip", action="store_true")
    args = parser.parse_args(argv)
    if args.check:
        problems = check(args.out, args.seed)
        for p in problems:
            print("FAIL", p)
        print("check:", "OK" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0
    manifest = write(args.out, args.seed, not args.no_pbip)
    print(json.dumps({"row_counts": manifest["row_counts"], "summary": manifest["summary"]}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
