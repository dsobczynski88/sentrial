# Results: what the method caught

Four quality problems were planted in the data. The answer key is in
[`data/signals_answer_key.csv`](../data/signals_answer_key.csv), and the lead times are in
[`data/signal_detection.csv`](../data/signal_detection.csv). All numbers are for seed 301.

## Injected problems and detection

| Signal | What was injected                                                                                                                | Caught by         | First flag                              | First Red / Action | At the data cut               |
| ------ | -------------------------------------------------------------------------------------------------------------------------------- | ----------------- | --------------------------------------- | ------------------ | ----------------------------- |
| S1     | Site 107 screen-fails 60 % of eligible subjects on the eGFR criterion from Sep 2025. The site is retrained (CAPA) from Jun 2026. | KRI-01            | Feb 2026 (+5 months)                    | Mar 2026 (+6)      | Green (fixed)                 |
| S2     | Protocol amendment 2 (Nov 2025): extra important "Kt/V sampling" deviations at every site, about 2.5 × the historical rate       | QTL-IPD           | Nov 2025 (+0)                           | Dec 2025 (+1)      | Action                        |
| S3     | Site 204 records AEs at 30 % of the true rate, for the whole study                                                               | KRI-06 (low side) | May 2025 (+6; first evaluable mid-2025) | Aug 2025           | Red                           |
| S4     | Site 303 loses its coordinator in Mar 2026: entry lag × 4, query closure × 5                                                     | KRI-09            | Mar 2026 (+0)                           | Apr 2026 (+1)      | Red                           |
| S4     | (same)                                                                                                                           | KRI-08            | May 2026 (+2)                           | May 2026 (+2)      | Green (few open queries left) |

`signal_detection.csv` holds these lead times. For a study-wide signal (S2), the study QTL is the right detector. KRI-03 shows S2 only weakly at site level, because every site moves together.

## False alarms

Outside the injected signals:

- **Study QTLs:** no Warnings or Actions.
- **Site KRIs:** 6.0 % of the 6,306 evaluable site-KRI-months are Amber or Red, and 2.0 % are Red.
  - KRI-11 (enrollment vs plan, a fixed operational target) contributes most: 24 % Amber or Red.
  - Most statistical KRIs are at or below the nominal 5 % Amber-or-Red rate. The exceptions are deviations (KRI-02, 7.7 %) and queries (KRI-07, 3.3 % Red), where real site differences are largest.

With 13 KRIs × 40 sites, about 26 Amber flags a month are expected by chance alone. That is why the dashboard shows BH q-values and why site flags trigger a *review*, not an automatic finding.

## Caveats

- **Synthetic.** Effect sizes were chosen so that the four signals are detectable. Real signals are often smaller and messier.
- **Small denominators.** A single study gives few events per site and month: 1–16 SAEs a month study-wide (mean about 8), and a few screens per site a month. Many points are Insufficient, and limits are wide. Monthly QTL-SAE is Insufficient in 9 of 24 months, so read its Cumulative series.
- **Baseline transferability.** The historical baseline assumes the prior studies are comparable (population, procedures, definitions). In practice the QTL team must justify it (ICH E6(R3)), and adjust or re-baseline when the protocol differs, as with amendment 2.
- **Multiplicity.** Site KRIs are screening tools. Use the q-values, the trend and the records (deviation listings, query ages) before acting.
- **Not validated software.** This is a demonstration. It is not a GxP-validated RBQM system.
