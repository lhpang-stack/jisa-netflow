"""Generate the reviewer-requested support, assignment and upstream-exclusion tables."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

DOMAINS = {"nf_bot_iot_v2":"BoT","nf_cse_cic_ids2018_v2":"CSE","nf_ton_iot_v2":"ToN","nf_unsw_nb15_v2":"UNSW"}

def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))

def render(supp):
    pairs=json.loads((supp/"matched-controls/paired-contrasts.json").read_text())
    selected=read(supp/"matched-controls/selected-units.csv")
    extra=json.loads((supp/"matched-controls/additional-contrasts.json").read_text())
    pur=read(supp/"purified-primary/clean-performance.csv")
    lines=["## S6. Assignment and group-budget controls",
           "",
           "At the nominal 1% threshold, each selected method is evaluated on the original balanced test role. The intervals below are paired t intervals over five model-fitting seeds on one fixed partition per domain. The random assignments are averaged within seed. These descriptive intervals are conditional on both the partition and the five assignments, and have no simultaneous coverage adjustment.",
           "", "| Domain | RF minus uniform | RF minus shuffled | Hard RF minus random | Joint RF minus score-only |",
           "|---|---:|---:|---:|---:|"]
    terms=["RF minus uniform groups","RF minus mean permuted assignment","Hard RF minus mean random support","RF jointly weighted minus RF score-only"]
    for dataset,name in DOMAINS.items():
        cells=[name]
        for term in terms:
            rows=[x for x in pairs if (x["dataset"],x["track"],x["metric"],x["contrast"])==(dataset,"test_balanced","recall_1",term)]
            if len(rows)!=1 or rows[0]["n_paired_seeds"]!=5:raise ValueError(term)
            a=rows[0];ll,ul=a["ci95_conditional"]
            cells.append(f'{100*a["mean"]:+.2f} [{100*ll:+.2f}, {100*ul:+.2f}]')
        lines.append("| "+" | ".join(cells)+" |")
    lines.extend(["","Entries are recall differences in percentage points, with 95% conditional intervals in brackets. In the next table both RF and random supports retain the same number of groups in each column, whether or not development selected that fraction.","",
        "| Domain | 25% of groups | 50% | 75% | Selected RF width (parameters) | Selected random width (parameters) |","|---|---:|---:|---:|---|---|"])
    for dataset,name in DOMAINS.items():
        cells=[name]
        fixed=sorted((v for v in extra["fixed_K"] if v["domain"]==dataset),key=lambda v:v["level"])
        if len(fixed)!=3:raise ValueError(dataset)
        for v in fixed:cells.append(f'{100*v["recall_1"]["mean"]:+.2f}')
        for arm in ["hard","random_support_"]:
            rows=[v for v in selected if v["dataset"]==dataset and v["arm"].startswith(arm) and v["track"]=="test_balanced"]
            def span(k):
                vals=[int(x[k]) for x in rows]
                return f"{min(vals):,}–{max(vals):,}"
            cells.append(f'{span("width")} ({span("parameters")})')
        lines.append("| "+" | ".join(cells)+" |")
    lines.extend(["","Hard-support pairs can retain different populations after exact-input exclusions. For each RF/random pair, we compared both methods on the intersection of unexposed balanced-test inputs under their two supports. Averaging first across the five random supports and then across the five fits gave mean recall differences of +0.06, +17.95, +2.07 and +14.42 points in BoT, CSE, ToN and UNSW. The smallest retained normal counts in these pairs were 2,896, 3,993, 4,362 and 962, respectively. Each pair's family counts, achieved FPR and partial AUC are in the control-novelty directory.","",
        "## S7. Reselecting on unexposed development inputs",
        "","All primary models are recalibrated after candidate-specific exclusions; all seven candidates are compared on their common eligible development rows. Each row below summarizes five fits evaluated on a seed-specific balanced-test cohort shared by the three selected methods. Method order is ordinary AE, GC-FIW, hard selection.","",
        "| Domain | Retained normals | Retained attacks | Recall | Observed FPR (%) |","|---|---:|---:|---|---|"])
    for dataset,name in DOMAINS.items():
        by=defaultdict(list)
        for x in pur:
            if (x["dataset"],x["role"],x["cohort"],x["alpha"])==(dataset,"test_balanced","common","0.01"):by[x["method"]].append(x)
        cells=[name]
        for col in ["normal","attack"]:
            v=[int(x[col]) for x in by["ordinary"]]
            cells.append(f'{min(v):,}–{max(v):,}' if min(v)!=max(v) else f'{min(v):,}')
        for col,scale,digits in [("recall",1,4),("fpr",100,2)]:
            cells.append(" / ".join(f'{scale*mean(float(x[col]) for x in by[m]):.{digits}f}' for m in ["ordinary","rf","hard"]))
        lines.append("| "+" | ".join(cells)+" |")
    lines+=["","The cohort-membership and clean-families files give row and family denominators. The targeted early-stopping refits answer a different question. They change only which held-out normal vectors select the epoch under the originally selected configuration. In the six most exposed hard-support cells, the change in balanced-test recall ranged from −0.2147 to +0.0159. All 18 model refits, their retained holdouts and their original and revised performance appear in targeted-holdout/sensitivity.csv.",""]
    roc=json.loads((supp/"matched-controls/common-fpr-contrasts.json").read_text())
    lines += ["## S8. Assignment effects at a common observed false-positive budget", "",
              "This diagnostic uses the balanced test labels only to describe each selected model’s ROC. It takes the greatest recall at an empirically attained FPR at or below 1%, without interpolation or splitting tied scores. The same selected model, score and row ordering as in S6 are verified by digest. No operating threshold from this diagnostic enters any fit, selection or frozen evaluation.", "",
              "| Domain | RF minus uniform | RF minus shuffled | Hard RF minus random | Joint RF minus score-only |","|---|---:|---:|---:|---:|"]
    for ds,name in DOMAINS.items():
        cells=[name]
        for term in terms:
            pair=[v for v in roc if (v["domain"],v["role"],v["cap"],v["contrast"])==(ds,"test_balanced",.01,term)]
            if len(pair)!=1 or pair[0]["n_paired_seeds"]!=5:raise ValueError((ds,term))
            cells.append(f'{100*pair[0]["mean"]:+.2f}')
        lines.append("| "+" | ".join(cells)+" |")
    lines += ["","Entries are percentage-point differences averaged over five fits. The evidence files give each seed’s attainable point, paired contrasts, the 5% cap, and the natural-prevalence test. As under the frozen calibration thresholds, score-only RF weighting gave higher ToN recall than joint weighting at the common 1% cap.",""]
    return "\n".join(lines)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("supplement",type=Path)
    args=parser.parse_args()
    print(render(args.supplement))

