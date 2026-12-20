"""Compare every development-selected allocation at the same empirical FPR cap, keeping ties intact."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_curve

from fiwae.provenance import sha256
from summarize_controls import ARMS, CONTRASTS, DOMAINS, SEEDS, stats

def compare(runs, data, out):
    out.mkdir(exist_ok=True, parents=True)
    points, contrasts = [], []
    for domain in DOMAINS:
        for role in ["test_balanced", "test_natural"]:
            label_path = data/domain/"arrays"/f"y_{role}.npy"
            labels = np.load(label_path)
            label_digest = sha256(label_path)
            scores_by_fit = {}
            for seed in SEEDS:
                unit = runs/domain/f"seed_{seed}"
                selected = json.loads((unit/"complete.json").read_text())["selected"]
                if set(selected) != set(ARMS):
                    raise ValueError(f"Missing selection {unit}")
                for arm, level in selected.items():
                    path = unit/arm/f"{role}_{level:.2f}.npy"
                    record = json.loads(path.with_suffix(".json").read_text())
                    if not record["selected"] or record["scores_sha256"]!=sha256(path) or record["test_inputs"]["y"]!=label_digest:
                        raise ValueError(path)
                    scores = np.load(path)
                    fpr,tpr,_ = roc_curve(labels,scores,drop_intermediate=False)
                    for cap in [0.01, 0.05]:
                        idx = np.flatnonzero(fpr<=cap)[-1]
                        scores_by_fit[seed,arm,cap]=float(tpr[idx])
                        points.append(dict(domain=domain,role=role,seed=seed,arm=arm,cap=cap,achieved_fpr=float(fpr[idx]),recall=float(tpr[idx])))
            for cap in [0.01,0.05]:
                for name,target,refs in CONTRASTS:
                    delta=[scores_by_fit[s,target,cap]-float(np.mean([scores_by_fit[s,r,cap] for r in refs])) for s in SEEDS]
                    contrasts.append(dict(domain=domain,role=role,cap=cap,contrast=name,delta=delta,**stats(delta)))
    with (out/"common-fpr-points.csv").open("w",newline="") as handle:
        writer=csv.DictWriter(handle,fieldnames=list(points[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(points)
    (out/"common-fpr-contrasts.json").write_text(json.dumps(contrasts,indent=2,allow_nan=False)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ["runs","data","out"]:p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    compare(a.runs,a.data,a.out)

