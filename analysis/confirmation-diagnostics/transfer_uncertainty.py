"""Paired, normal-pattern resampling for frequency sensitivity of the original confirmed score archive."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

METHODS=["ordinary_ae","gc_fiw","hard_selection_ae"]

def paired_intervals(hits,weights,*,repetitions=2000,seed=90623):
    hits=np.asarray(hits,dtype=np.float64);weights=np.asarray(weights,dtype=np.float64)
    if hits.ndim!=2 or weights.shape!=(len(hits),) or np.any(weights<=0):
        raise ValueError("Expected rows of per-pattern hit rates and positive source multiplicities")
    if not np.isfinite(hits).all() or not np.isfinite(weights).all() or np.any((hits<0)|(hits>1)):
        raise ValueError("Invalid pattern observations")
    rng=np.random.default_rng(seed)
    n=len(hits);boot=np.empty((repetitions,3,hits.shape[1]))
    for start in range(0,repetitions,8):
        size=min(8,repetitions-start)
        draw=rng.integers(0,n,(size,n))
        counts=np.stack([np.bincount(v,minlength=n) for v in draw])
        equal=(counts@hits)/n
        w=counts*weights
        occurrence=(w@hits)/w.sum(axis=1)[:,None]
        boot[start:start+size]=np.stack([equal,occurrence,occurrence-equal],axis=1)
    estimate=np.stack([hits.mean(axis=0),np.average(hits,axis=0,weights=weights),
                       np.average(hits,axis=0,weights=weights)-hits.mean(axis=0)])
    return estimate,np.quantile(boot,[.025,.975],axis=0)

def main(args):
    domain=args.data.name
    frozen=json.loads(args.metrics.read_text())
    old=next(d for d in frozen["datasets"] if d["dataset_id"]==domain)
    with args.npz.open("rb") as f:
        actual=hashlib.file_digest(f,"sha256").hexdigest()
    if actual!=old["scores_sha256"]: raise ValueError("This analysis requires the byte-identical confirmation scores")
    frequency=args.data/"source-frequency/confirmation_normal_multiplicity.npz"
    vectors=[]
    with np.load(frequency) as f,np.load(args.npz) as z:
        normal=z["labels"]==0
        if not np.array_equal(z["source_row_index"][normal],f["source_row_index"]): raise ValueError("Row order mismatch")
        if len(np.unique(f["pattern"]))!=normal.sum(): raise ValueError("Expected unique sampled signatures")
        weight=f["source_normal_records"]
        for method in METHODS:
            for k in [1,5]:
                fits=[u for u in old["models"] if u["method"]==method]
                if len(fits)!=5: raise ValueError("Expected the five original seeds")
                vectors.append(np.mean([z[f"{method}__seed_{u['seed']}"][normal]>=u["thresholds"][f"fixed_fpr_{k}pct"] for u in fits],axis=0))
    x=np.stack(vectors,axis=1)
    est,ci=paired_intervals(x,weight)
    rows=[]
    for i,m in enumerate(METHODS):
        for j,k in enumerate([1,5]):
            idx=i*2+j
            rows.append(dict(method=m,nominal=k/100, estimates={
                label:dict(point=est[r,idx],low=ci[0,r,idx],high=ci[1,r,idx])
                for r,label in enumerate(["equal_pattern","archive_occurrences_of_selected_patterns","occurrence_minus_equal"])}))
    args.out.parent.mkdir(exist_ok=True,parents=True)
    args.out.write_text(json.dumps(dict(domain=domain,score_archive_sha256=actual,draws=2000,seed=90623,
        analysis="post-review paired empirical bootstrap of sampled normal signatures, five fitted seeds held fixed",
        unique_normals=len(weight),source_normals_represented=int(weight.sum()),
        largest_pattern_multiplicity=int(weight.max()),effective_frequency_weighted_n=float(weight.sum()**2/np.dot(weight,weight)),
        rows=rows),indent=2,allow_nan=False)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for s in ["npz","metrics","data","out"]: p.add_argument("--"+s,type=Path,required=True)
    main(p.parse_args())
