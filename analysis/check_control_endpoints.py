"""Independently reconcile saved test scores, candidate cutoffs, confusion counts and family recalls."""
import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score
from fiwae.provenance import sha256
from summarize_controls import DOMAINS,SEEDS

def read(path):
    return json.loads(path.read_text())

def verify(runs,data):
    counts=[]
    for ds in DOMAINS:
        arrays=data/ds/"arrays"
        for role in ["test_balanced","test_natural"]:
            actual={name:sha256(arrays/f"{name}_{role}.npy") for name in ["X","y","attack"]}
            y=np.load(arrays/f"y_{role}.npy")
            f=np.load(arrays/f"attack_{role}.npy")
            groups={str(g):np.where((f==g)&(y==1))[0] for g in np.unique(f[y==1])}
            for seed in SEEDS:
                n=0
                unit=runs/ds/f"seed_{seed}"
                selection=read(unit/"complete.json")["selected"]
                for arm,level in selection.items():
                    hard=arm=="hard" or arm.startswith("random_support_")
                    levels=[.25,.5,.75] if role=="test_balanced" and hard else [level]
                    for point in levels:
                        meta=read(unit/arm/f"candidate_{point:.2f}.json")
                        path=unit/arm/f"{role}_{point:.2f}.npy"
                        rec=read(path.with_suffix(".json"))
                        if rec["test_inputs"]!=actual or rec["scores_sha256"]!=sha256(path) or rec["selected"]!=(level==point):raise ValueError(path)
                        scores=np.load(path)
                        if scores.shape!=y.shape or not np.isfinite(scores).all():raise ValueError(path)
                        for k,threshold in meta["thresholds"].items():
                            hit=scores>=threshold
                            cm=np.bincount(y.astype(int)*2+hit,minlength=4).reshape(2,2)
                            obs=rec["at_threshold"][k]
                            if threshold!=obs["threshold"] or cm.tolist()!=obs["confusion_matrix"]:raise ValueError((path,k))
                            np.testing.assert_allclose([cm[1,1]/cm[1].sum(),cm[0,1]/cm[0].sum()],[obs["recall"],obs["false_positive_rate"]],rtol=0,atol=1e-12)
                            if k=="1pct":
                                if set(groups)!=set(rec["families_1pct"]):raise ValueError(path)
                                for g,idx in groups.items():
                                    q=rec["families_1pct"][g]
                                    if (len(idx),int(hit[idx].sum()))!=(q["count"],q["detected"]):raise ValueError((path,g))
                        np.testing.assert_allclose(roc_auc_score(y,scores,max_fpr=.01),rec["pauc_standardized_1pct"],rtol=0,atol=1e-12)
                        n+=1
                if n!=(27 if role=="test_balanced" else 15):raise ValueError(n)
                counts.append(dict(domain=ds,seed=seed,role=role,score_vectors=n,threshold_confusion_tables=2*n))
    return dict(score_vectors=sum(x["score_vectors"] for x in counts),threshold_confusion_tables=sum(x["threshold_confusion_tables"] for x in counts),cells=counts)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ["runs","data","out"]:p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    a.out.write_text(json.dumps(verify(a.runs,a.data),indent=2)+"\n")

