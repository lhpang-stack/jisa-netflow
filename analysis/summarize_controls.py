"""Summarize predeclared comparisons across paired fitting seeds and fixed control assignments."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.stats import t


DOMAINS = ["nf_bot_iot_v2","nf_cse_cic_ids2018_v2","nf_ton_iot_v2","nf_unsw_nb15_v2"]
SEEDS = list(range(20260827, 20260832))
ARMS = ["ordinary","rf","uniform","hard","score_only"]
ARMS.extend(f"{name}_{i}" for i in range(1,6) for name in ["permuted","random_support"])
CONTRASTS = [
    ("RF minus ordinary","rf",["ordinary"]),
    ("Uniform groups minus ordinary","uniform",["ordinary"]),
    ("RF minus uniform groups","rf",["uniform"]),
    ("RF minus mean permuted assignment","rf",[f"permuted_{i}" for i in range(1,6)]),
    ("Hard RF minus mean random support","hard",[f"random_support_{i}" for i in range(1,6)]),
    ("RF jointly weighted minus RF score-only","rf",["score_only"]),
    ("Hard RF minus soft RF","hard",["rf"]),
]


def stats(data):
    values = np.array(data, dtype=float)
    if not len(values) or not np.isfinite(values).all():
        raise ValueError("No finite paired values")
    mu = float(values.mean())
    half = t.ppf(.975, len(values)-1)*values.std(ddof=1)/np.sqrt(len(values)) if len(values)>1 else None
    return {"n_paired_seeds":len(values),"mean":mu,
            "ci95_conditional":None if half is None else [float(mu-half),float(mu+half)],
            "min":float(values.min()),"max":float(values.max()),"positive":int(sum(values>0)),
            "negative":int(sum(values<0)),"ties":int(sum(values==0))}


def metrics(d):
    a = d["at_threshold"]
    return {"recall_1":a["1pct"]["recall"],"fpr_1":a["1pct"]["false_positive_rate"],
            "recall_5":a["5pct"]["recall"],"fpr_5":a["5pct"]["false_positive_rate"],
            "standardized_pauc_1":d["pauc_standardized_1pct"]}


def load(path):
    return json.loads(path.read_text())


def summarize(root, partial=False):
    units = []
    matched_k = []
    gaps = []
    for dataset in DOMAINS:
        for seed in SEEDS:
            path = root/dataset/f"seed_{seed}"
            if not (path/"complete.json").exists():
                gaps.append([dataset,seed])
                continue
            selected = load(path/"selected.json")
            if set(selected) != set(ARMS):
                raise ValueError(f"Unexpected methods in {path}")
            for arm, val in selected.items():
                base = path/arm
                record = load(base/f"candidate_{val:.2f}.json")
                for track in ["test_balanced","test_natural"]:
                    outcome = load(base/f"{track}_{val:.2f}.json")
                    if not outcome["selected"]: raise ValueError("Selection record disagrees")
                    units.append(dict(dataset=dataset,seed=seed,arm=arm,track=track,selected=val,
                                      groups=len(record["support"]),width=record["width"],
                                      parameters=record["parameters"],**metrics(outcome)))
                if arm=="hard" or arm.startswith("random_support_"):
                    for value in [.25,.50,.75]:
                        candidate = load(base/f"candidate_{value:.2f}.json")
                        outcome = load(base/f"test_balanced_{value:.2f}.json")
                        matched_k.append(dict(dataset=dataset,seed=seed,arm=arm,fraction=value,
                                        groups=len(candidate["support"]),width=candidate["width"],
                                        parameters=candidate["parameters"],**metrics(outcome)))
    if gaps and not partial:
        raise ValueError(f"Missing {len(gaps)} of 20 units")
    summaries = []
    for domain in DOMAINS:
        for track in ["test_balanced","test_natural"]:
            rows = {(r["seed"],r["arm"]):r for r in units if r["dataset"]==domain and r["track"]==track}
            seeds = [s for s in SEEDS if (s,"ordinary") in rows]
            if not seeds: continue
            for contrast,focal,refs in CONTRASTS:
                for metric in ["recall_1","fpr_1","recall_5","fpr_5","standardized_pauc_1"]:
                    delta = [rows[s,focal][metric] - np.mean([rows[s,r][metric] for r in refs]) for s in seeds]
                    summaries.append(dict(dataset=domain,track=track,contrast=contrast,metric=metric,
                                          seeds=seeds,delta=list(delta),**stats(delta)))
    return {"scope":"post-review matched controls", "complete":not gaps, "missing_units":gaps,
            "selected_method_units":units,"paired_contrasts":summaries,"hard_matched_k":matched_k}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runs",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--partial",action="store_true")
    a=p.parse_args()
    a.output.write_text(json.dumps(summarize(a.runs,a.partial),indent=2,allow_nan=False)+"\n")
