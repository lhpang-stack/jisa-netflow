## S6. Assignment and group-budget controls

At the nominal 1% threshold, each selected method is evaluated on the original balanced test role. The intervals below are paired t intervals over five model-fitting seeds on one fixed partition per domain. The random assignments are averaged within seed. These descriptive intervals are conditional on both the partition and the five assignments, and have no simultaneous coverage adjustment.

| Domain | RF minus uniform | RF minus shuffled | Hard RF minus random | Joint RF minus score-only |
|---|---:|---:|---:|---:|
| BoT | +0.18 [-0.03, +0.38] | +0.24 [+0.02, +0.46] | +0.21 [-0.07, +0.49] | +0.25 [+0.07, +0.43] |
| CSE | +7.24 [-2.88, +17.36] | +5.87 [-1.65, +13.39] | +17.36 [+8.29, +26.44] | +0.20 [-12.50, +12.91] |
| ToN | +1.02 [-2.85, +4.88] | +3.10 [-0.07, +6.27] | +3.06 [-0.14, +6.27] | -7.08 [-10.85, -3.32] |
| UNSW | +4.65 [-3.92, +13.22] | +0.95 [-7.87, +9.78] | +18.22 [+15.71, +20.74] | +1.70 [-15.38, +18.77] |

Entries are recall differences in percentage points, with 95% conditional intervals in brackets. In the next table both RF and random supports retain the same number of groups in each column, whether or not development selected that fraction.

| Domain | 25% of groups | 50% | 75% | Selected RF width (parameters) | Selected random width (parameters) |
|---|---:|---:|---:|---|---|
| BoT | +30.21 | +2.93 | +0.41 | 114–514 (48,130–150,930) | 27–515 (25,771–151,187) |
| CSE | +31.79 | +20.54 | +7.19 | 135–172 (53,527–63,036) | 150–438 (57,382–131,398) |
| ToN | +7.89 | +3.80 | +3.77 | 109–152 (46,845–57,896) | 128–393 (51,728–119,833) |
| UNSW | +8.91 | +25.83 | +25.17 | 13–590 (20,883–170,462) | 17–570 (23,201–165,322) |

Hard-support pairs can retain different populations after exact-input exclusions. For each RF/random pair, we compared both methods on the intersection of unexposed balanced-test inputs under their two supports. Averaging first across the five random supports and then across the five fits gave mean recall differences of +0.06, +17.95, +2.07 and +14.42 points in BoT, CSE, ToN and UNSW. The smallest retained normal counts in these pairs were 2,896, 3,993, 4,362 and 962, respectively. Each pair's family counts, achieved FPR and partial AUC are in the control-novelty directory.

## S7. Reselecting on unexposed development inputs

All primary models are recalibrated after candidate-specific exclusions; all seven candidates are compared on their common eligible development rows. Each row below summarizes five fits evaluated on a seed-specific balanced-test cohort shared by the three selected methods. Method order is ordinary AE, GC-FIW, hard selection.

| Domain | Retained normals | Retained attacks | Recall | Observed FPR (%) |
|---|---:|---:|---|---|
| BoT | 29,683–29,700 | 29,999–30,000 | 0.9525 / 0.9559 / 0.9538 | 1.02 / 1.10 / 1.09 |
| CSE | 29,738–29,907 | 29,982–29,995 | 0.3277 / 0.4617 / 0.4620 | 1.03 / 1.09 / 1.04 |
| ToN | 29,913–29,972 | 29,824–29,905 | 0.2142 / 0.2653 / 0.2652 | 0.87 / 0.87 / 0.96 |
| UNSW | 29,817 | 22,786 | 0.5355 / 0.6941 / 0.9002 | 1.06 / 1.09 / 1.11 |

The cohort-membership and clean-families files give row and family denominators. The targeted early-stopping refits answer a different question. They change only which held-out normal vectors select the epoch under the originally selected configuration. In the six most exposed hard-support cells, the change in balanced-test recall ranged from −0.2147 to +0.0159. All 18 model refits, their retained holdouts and their original and revised performance appear in targeted-holdout/sensitivity.csv.

## S8. Assignment effects at a common observed false-positive budget

This diagnostic uses the balanced test labels only to describe each selected model’s ROC. It takes the greatest recall at an empirically attained FPR at or below 1%, without interpolation or splitting tied scores. The same selected model, score and row ordering as in S6 are verified by digest. No operating threshold from this diagnostic enters any fit, selection or frozen evaluation.

| Domain | RF minus uniform | RF minus shuffled | Hard RF minus random | Joint RF minus score-only |
|---|---:|---:|---:|---:|
| BoT | +0.11 | +0.18 | +0.23 | +0.17 |
| CSE | +5.58 | +4.87 | +16.32 | +2.84 |
| ToN | +1.03 | +3.78 | +1.12 | -7.28 |
| UNSW | +7.82 | +3.19 | +19.72 | +1.79 |

Entries are percentage-point differences averaged over five fits. The evidence files give each seed’s attainable point, paired contrasts, the 5% cap, and the natural-prevalence test. As under the frozen calibration thresholds, score-only RF weighting gave higher ToN recall than joint weighting at the common 1% cap.

