# Supplementary evidence for the NetFlow study

## S1. What was weighted and retained

A group is a retained engineered variable. All retained one-hot columns for a categorical variable form one group. Each retained numeric variable occupies a single column. TCP_FLAGS, CLIENT_TCP_FLAGS and SERVER_TCP_FLAGS were expanded into bits before grouping. Each retained bit forms its own group and can receive its own floor or be selected independently. Empty groups do not contribute to the denominator or the ranking. The complete zero-based index map and ordered column names are in `tables/group_map.json`. The fitted partition is the unit over which the conservation identity holds.

| Domain | Nonempty groups | Flag-bit groups | Encoded columns | Groups in selected hard models (min–max) | Selected columns (min–max) | Parameters (min–max) |
|---|---:|---:|---:|---:|---:|---:|
| BoT | 52 | 15 | 528 | 26–39 | 111–514 | 47,359–150,930 |
| CSE | 57 | 21 | 452 | 15–43 | 135–172 | 53,527–63,036 |
| ToN | 59 | 22 | 416 | 15–45 | 109–152 | 46,845–57,896 |
| UNSW | 51 | 14 | 602 | 13–39 | 13–590 | 20,883–170,462 |

For hard selection the count is the ceiling of the chosen fraction times the number of nonempty groups. Ties in the floored group weights are broken alphabetically by group name. A higher development recall wins, followed by higher average precision, then the smaller retained fraction. Ties in development selection for GC-FIW use the same criteria, with smaller strength preferred. `tables/allocation.json` gives the selected support and dimensions for each seed. Parameter counts include both encoder and decoder.

For a group with width b in an input of dimension d, its fraction of the total mixed objective is the sum of (1−λ)b/d and λq/Σq. The first term is fixed by the encoding for a given λ. The second represents floored, normalized RF weight. Their sums over groups are 1−λ and λ respectively. These are coefficients in the loss and score. A group's contribution to an observed loss also depends on the residuals on that record. For seed 20260827 in CSE, ICMP_TYPE occupied 136 of 452 columns and λ was 0.25. Its share of the total objective was 22.6454%, made up of 22.5664 percentage points from the width term and 0.0791 points from the importance term. Thus 0.349% of this group's assigned share came from importance, despite importance accounting for 25% of the total allocation. At λ = 1, every group's width term is zero.

| Domain | Mean width / importance coefficient | Top-quarter share of floored weights | Effective group count | Hard minus GC balanced recall |
|---|---:|---:|---:|---:|
| BoT | 0.20 / 0.80 | 0.5990 | 26.53 | −0.0019 |
| CSE | 0.55 / 0.45 | 0.6214 | 28.80 | +0.0557 |
| ToN | 0.60 / 0.40 | 0.7682 | 20.04 | −0.0001 |
| UNSW | 0.25 / 0.75 | 0.7303 | 15.70 | +0.2000 |

All entries are means over five paired exploratory fits on a single outer split per domain. For the descriptive concentration analysis added during revision, the top quarter contains ceil(G/4) groups. The effective group count is the reciprocal of Σ(q/Σq)². UNSW combines a large hard-selection advantage with the smallest effective group count. ToN has the highest top-quarter share and nearly identical mean recall for hard and continuous allocation. These four domains provide no defensible rule for selecting an allocation from concentration alone. A separate normal-data measure of redundancy is available from the conditional-query audit in S3. The median relative reduction in prediction error for its top-quarter queried groups was 0.9861, 0.9840, 0.9824 and 0.9961 in BoT, CSE, ToN and UNSW, respectively. These estimates concern a linear Gaussian predictor and a ranking from the bootstrap RF cache. High normal predictability occurs in all four domains despite different hard-versus-continuous rankings. Neither measure establishes a causal explanation for that ranking.

The 0.05 semantic floor predates the corrected four-domain runs. It lower-bounds each group's importance at one twentieth of the mean untruncated importance and keeps low-ranked groups in the continuous loss. The corrected implementation removed the second, per-column floor while preserving that numerical convention. A descriptive sensitivity calculation on the 20 archived weight vectors holds deployment choices and λ fixed: raising the floor from 0.05 to 0.10 changed the total variation distance between mixed allocation shares by at most 0.01174 across the fitted units. At 0.20 the corresponding maximum was 0.04112. This is a sensitivity of coefficients. It gives no estimate of the recall or FPR of a retrained detector with another floor. `tables/allocation.json` contains all 20 values.

## S2. Fixed thresholds and the confirmation population

Each domain used a single set of outer role memberships. Both the RF and the internally held-out normal early-stopping sample vary with the fitting seed, along with AE initialization and training. The paired five-seed t intervals quantify variability across these paired fits. They do not estimate variability across sampled outer splits, sites, future traffic or attack families. The exploratory feature-importance and development roles each contain 15,000 normal and 15,000 attack records per domain. Sampling initially used attack strata, then the algorithm allocated complete 41-field signature groups subject to binary-class role quotas. Attack families consequently had unequal representation. `tables/role_composition.json` identifies the family mappings, counts and independent array digests. Validation also includes a tally by original attack string. The grouped taxonomy in that file is an earlier descriptive taxonomy and is distinct from the confirmation family definition.

Nominal thresholds are empirical 99th and 95th percentiles of the corresponding model's normal calibration scores, using NumPy's higher order-statistic convention. A score equal to the threshold is flagged. Repeated values at that threshold can change the attained calibration FPR. The realized confirmation FPR is the false-positive count divided by 20,000 selected normal patterns. Each selected eligible source signature has one vote. The normal calibration fraction instead weights records, allowing several records with one signature. The low-FPR ranking measure is McClish-standardized partial ROC area on the actual 0–1% FPR range. Its random-ranking baseline is 0.5.

| Domain and fitted method | Nominal 1%: actual FPR (%) | Attack recall | Nominal 5%: actual FPR (%) | Attack recall | Standardized pAUC 0–1% |
|---|---:|---:|---:|---:|---:|
| CSE ordinary AE | 1.020 | 0.6218 | 5.230 | 0.8446 | 0.7246 |
| CSE GC-FIW | 1.009 | 0.7442 | 4.999 | 0.8928 | 0.7527 |
| CSE hard selection | 0.938 | 0.7331 | 4.445 | 0.8639 | 0.7627 |
| ToN ordinary AE | 1.591 | 0.3794 | 8.251 | 0.6270 | 0.6181 |
| ToN GC-FIW | 1.498 | 0.4162 | 8.226 | 0.6263 | 0.6121 |
| ToN hard selection | 1.598 | 0.4026 | 8.169 | 0.5968 | 0.6195 |

All entries are arithmetic means of five seed-specific evaluations. `tables/operating_points.json` gives numerators, denominators, observed FPR, recall and the actual threshold for each method and seed at both nominal points. Both operating points overshot on ToN for every one of the 15 model units. At the nominal 1% point the observed FPR ranged from 1.430% to 1.755%, or 286 to 351 false alerts per 20,000 selected normal patterns. At the nominal 5% point the range was 7.565–8.605%, or 1,513 to 1,721 alerts. The overshoot therefore survives both the choice of allocation and the change in operating point. GC-FIW recovered more attack patterns than the ordinary AE at the nominal 1% threshold, while its mean standardized pAUC on ToN was lower. Two tail counts per model cannot identify the shape or cause of a distributional shift or reconstruct the low-FPR ROC curve.

The score-blind capacity checks found 282,211 previous 41-field signatures in CSE and 277,589 in ToN among 285,000 records per domain. After excluding previously used source rows and previously seen signatures, 18,287,568 CSE rows and 15,851,063 ToN rows remained. These are counts of rows before family-closure filtering. Among all 2,630 distinct eligible CSE Web patterns, 407 were family-closed, and 2,223 also carried names outside that family. For high-capacity families, the stored inspection counts only establish lower bounds on eligible patterns. Confirmation drew 20,000 distinct eligible normal signatures and 200 per attack family. The normal FPR does not estimate how often alerts would fire across occurrence-weighted source flows. The equal attack quotas give recall averaged uniformly over the represented families. The frozen-threshold results are those of the original score run.

## S3. Four development audits

The following diagnostics use the historical development roles. Each had a decision criterion requiring at least two of CSE, ToN and UNSW to pass all within-domain criteria. BoT, close to ceiling for ordinary AE recall in the exploratory comparison, was reported separately from that decision. A failed gate leaves the stated operational hypothesis unsupported. The diagnostics share data and an importance cache. Their p-values are specific to each reference distribution. They do not jointly estimate the information value of RF weighting in a trained detector.

**Residual order.** Two hundred attack-stratified bootstrap RF fits on the importance role supplied pairwise ranking frequencies. A candidate directed edge required ordering frequency at least 0.975 and strictly ordered bootstrap medians. A deterministic graph reduced redundant comparisons. Each ordinary AE seed supplied normal-reference midrank Gaussian scores from the reserved 50% of normal calibration records. For each validation attack label with at least 20 records, the statistic counted ordered graph edges whose higher-ranked feature had the larger mean normal-referenced group residual. Ties contributed one half. Results were reduced by median across families and then seeds. The comparison used 10,000 relabelings of the graph, preserving its topology, and 5,000 family-cluster bootstrap draws with seeds kept together. Domain admission required at least ceil(0.20G) nodes and ceil(0.10G) edges, concordance ≥0.60, lower 95% interval bound >0.50, one-sided Holm-adjusted p ≤0.05 across the three decision domains, at least four of five seed medians ≥0.55, and positive-shift coverage ≥0.60. BoT was outside the Holm family.

**Radial input distance.** Each of five reference samples of 10,000 normal training rows supplied the center and mean normal squared distance per group (scale floor 10⁻⁸). Group-centered squared distances were divided by these scales, then averaged with uniform or RF weights. RF weights were obtained from the 200-fit cache, normalized by their mean, floored at 0.05 and normalized again. The null shuffled the same multiset of weights over group names 1,000 times. Every score had its own threshold on normal calibration records. Family-macro recall on validation included labels with at least 50 records. Passing required all five reference FPRs in [0.005, 0.015], median recall gains of at least 0.02 over both uniform weights and the random median, unadjusted one-sided permutation p ≤0.05, wins over both comparators on at least four reference draws, and worst family loss ≤0.02 relative to uniform.

**Linear training capacity.** Rank-16 PCA analogues independently varied the training subspace and the residual score between uniform and RF-weighted allocation. The main contrast was weighted training with uniform scoring minus uniform training with uniform scoring. Each alternative score received its own threshold from the normal calibration role. The standardized group allocation came from the cached 200-fit RF median. Validation macro recall included attack labels with at least 50 records. Ninety-nine group-label permutations rebuilt the weighted normal subspace and scored uniformly. Domain admission required realized validation FPR in [0.005, 0.015], a macro-recall difference ≥0.02, add-one one-sided permutation p ≤0.05, and worst family loss ≤0.02. The training-and-scoring contrast in a nonlinear AE is a separate quantity.

**Conditional queries.** A Gaussian linear conditional-mean predictor used 80% of the normal training role, shrinking the covariance 10% toward a scaled identity. Its reference predicted held-out groups by their marginal normal means. The RF query set contained the top ceil(0.25G) groups by bootstrap-median importance. On the remaining normal fifth, predictability for group g was 1 − conditional MSE / marginal MSE. Stage 1 required median predictability ≥0.10, at least 60% of queried groups ≥0.05, and a negative upper 95% bootstrap bound on mean paired conditional-minus-marginal error (2,000 record draws). Stage 2 used the maximum normal empirical percentile of the queried group errors. Each estimator was separately calibrated on normal calibration data. Conditional scoring had to achieve validation FPR in [0.005, 0.015], at least a 0.02 macro-recall gain above the marginal predictor across labels with at least 50 records, nonnegative gains in at least 60% of eligible labels, and a family-bootstrap lower 95% bound ≥−0.01 (5,000 draws). Stage 3 required recall at least 0.02 above the median of 1,000 uniform random sets of the same size, unadjusted one-sided p ≤0.05, and worst family recall within 0.02 of or above the random-set median worst family recall. Each random set received its own normal-only calibration threshold. Each p-value is (1 + number of random sets attaining at least the RF set's macro recall) / 1,001. The calculation compares alternative query sets for this predictor. It does not compare random weights in GC-FIW.

| Domain | Residual concordance, adjusted p¹ | Radial gain vs uniform, p | Linear capacity gain, p | Conditional gain vs marginal | Query gain vs random median, p | Query stages passed |
|---|---:|---:|---:|---:|---:|:---|
| BoT | 0.6875, 0.00030 | +0.0842, 0.1748 | −0.0357, 0.97 | +0.2800 | +0.0915, 0.1558 | 1, 2 |
| CSE | 0.5833, 0.05909 | +0.2732, 0.0050 | −0.3305, 1.00 | −0.0833 | +0.1122, 0.1958 | 1 |
| ToN | 0.5357, 0.60034 | +0.0076, 0.3536 | −0.0565, 1.00 | +0.0309 | −0.0361, 0.8462 | 1, 2 |
| UNSW | 0.5000, 0.64984 | +0.2552, 0.0649 | −0.4409, 1.00 | +0.2508 | +0.0783, 0.1049 | 1, 2 |

¹ For BoT this is the unadjusted value. In the radial column the displayed gain is against uniform allocation, while its p-value uses weight permutations. Across decision domains, the respective pass counts for residual order, radial distance, linear capacity and conditional queries were 0, 1, 0 and 0 out of three. CSE passed the radial gate. The other diagnostics did not reach the two-domain threshold. These exploration rules did not apply a single multiplicity correction across all four hypotheses. All gates and domain outcomes are reported to make the size and scope of the search visible. `tables/interpretation_audits.json` gives per-domain tests and gate outcomes.

## S4. What the same normal scores estimate under different weights

The historical CSE and ToN confirmation score archives reconstructed during revision matched the archived SHA-256 digests. The labels, source row order and numerical score members are therefore bound to the original evaluations. We retained every historically selected model and its two thresholds. Each comparison below gives one vote to each of the 20,000 sampled normal patterns, then weights each of those same patterns by the number of normal records with that signature in the complete source archive. For a model with threshold t, the estimates are the mean of I(score ≥ t) and the weighted mean of the same indicator. Across the five fitted models, we averaged the alerts on each pattern before estimating the change in FPR. The same source frequencies apply to all methods.

| Domain | Method | Nominal 1%: equal / frequency (%) | Nominal 5%: equal / frequency (%) | Recall at actual FPR ≤1% |
|---|---|---:|---:|---:|
| CSE | Ordinary AE | 1.020 / 0.975 | 5.230 / 5.195 | 0.6073 |
| CSE | GC-FIW | 1.009 / 0.967 | 4.999 / 4.910 | 0.7539 |
| CSE | Hard selection | 0.938 / 0.934 | 4.445 / 4.527 | 0.7423 |
| ToN | Ordinary AE | 1.591 / 0.954 | 8.251 / 4.990 | 0.3463 |
| ToN | GC-FIW | 1.498 / 0.897 | 8.226 / 4.971 | 0.3682 |
| ToN | Hard selection | 1.598 / 0.959 | 8.169 / 5.010 | 0.3334 |

The final column uses equal confirmation-pattern weights and the greatest attainable empirical recall at the stated budget, keeping tied scores together. It uses evaluation labels only for the retrospective ROC calculation. The two FPR columns use the original calibration thresholds. The eligible patterns represented 21,615 normal source records in CSE and 33,473 in ToN. The ToN GC-FIW change at nominal 1% was −0.601 percentage points. A paired empirical bootstrap over sampled normal signatures (2,000 resamples, fixed model seeds) gave a percentile interval of −0.660 to −0.540 percentage points. The CSE change was −0.042 percentage points, with interval −0.076 to +0.006. These intervals condition on the observed cohort and fitted models. They do not extrapolate to excluded patterns or account for temporal or host dependence.

## S5. Historical performance after exclusion of exact input matches

For each seed, all three methods were evaluated on precisely the same surviving rows. An exploratory test row was retained only when its full encoded vector and its vector projected onto the selected hard support were both absent from all four development roles. The following table uses the original calibration thresholds. Each triple is ordered as ordinary AE, GC-FIW, hard selection.

| Domain | Balanced attack rows retained (range across seeds) | Recall on retained attacks | FPR on retained normals (%) |
|---|---:|---|---|
| BoT | 29,999–30,000 | 0.9525 / 0.9559 / 0.9539 | 1.02 / 1.10 / 1.12 |
| CSE | 10,084–29,995 | 0.4634 / 0.5668 / 0.6809 | 3.48 / 3.77 / 3.47 |
| ToN | 29,824–29,905 | 0.2142 / 0.2653 / 0.2652 | 0.87 / 0.87 / 0.96 |
| UNSW | 10,489–22,786 | 0.5534 / 0.7218 / 0.9231 | 4.86 / 4.34 / 4.56 |

Each balanced test originally contained 30,000 attacks and 30,000 normal records. The filtered cohorts differ across supports and can change both normal-tail behavior and family coverage. The full seed-specific tables report the retained normal and attack counts, per-family denominators, missing-family handling, and attainable recall at a common FPR. The two confirmation archives have an original whole-file digest for all scores. For the exploratory roles we independently verified both threshold-specific metric objects against the archived evaluations; the available digests do not prove the historical identity of every exploratory score.
