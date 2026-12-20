"""Evaluate three post-review refits without changing their fitted parameters or cutoffs."""
import argparse
import hashlib
import json
import os
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score, roc_curve
import torch

from fiwae.model import Autoencoder
from fiwae.netflow_baseline import _training_view, fixed_fpr_threshold, load_pilot_config
from fiwae.train_baseline import reconstruction_errors

GRIDS = {"ordinary":[0.0],"rf":[0.25,0.50,1.00],"hard":[0.25,0.50,0.75]}
DEVELOPMENT = ["ae_train","feature_weight","threshold_calibration","validation"]
EXPLORATORY = ["test_balanced","test_natural"]
TAIL_Q = [.5,.75,.9,.925,.95,.975,.985,.99,.9925,.995,.9975,.999]
ROC_BUDGETS = [.001,.0025,.005,.0075,.01,.02,.05]

def digest(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def read(p):
    return json.loads(p.read_text())

def dump(p,val):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False,mode="w") as out:
        json.dump(val,out,indent=2,allow_nan=False)
        out.write("\n")
    os.replace(out.name,p)

def seal(unit, output):
    rows, selected = {}, {}
    for name, grid in GRIDS.items():
        candidates=[]
        for v in grid:
            stem = unit/name/f"candidate_{v:.2f}"
            file = Path(str(stem)+".json")
            c=read(file)
            if c["method"] != name or c["value"] != v or digest(Path(str(stem)+".pt")) != c["checkpoint_sha256"]:
                raise ValueError(f"Invalid record or checkpoint {stem}")
            candidates.append((c,file))
        best, _ = max(candidates,key=lambda item: (item[0]["development"]["recall"],item[0]["development"]["average_precision"],-item[0]["value"]))
        selected[name]=best
        rows[name]=dict(selected=best["value"],candidates={str(c["value"]):digest(f) for c,f in candidates})
    record=dict(binding_sha256=digest(unit/"binding.json"),selection=rows)
    target=output/"core_seal.json"
    if target.exists() and record != read(target):
        raise ValueError("Core candidates changed after sealing")
    dump(target,record)
    full=unit/"selected.json"
    if full.exists() and any(read(full)[k]!=v["value"] for k,v in selected.items()):
        raise ValueError("Core and full selection disagree")
    if full.exists():
        dump(output/"full_selection_check.json",dict(full_selection_sha256=digest(full),core_selection_sha256=digest(target)))
    return selected

def operating(y, family, scores, keep, cutoffs):
    retained={}
    for label in np.unique(family[y==1]):
        target=(y==1)&(family==label)
        held=target&keep
        retained[str(label)]={"eligible":int(target.sum()),"retained":int(held.sum()),"recall_1pct":
            float((scores[held]>=cutoffs["1pct"]).mean()) if held.any() else None}
    out={"normal_retained":int(sum((y==0)&keep)),"normal_eligible":int(sum(y==0)),
         "attack_retained":int(sum((y==1)&keep)),"attack_eligible":int(sum(y==1)),"families":retained,"fixed":{}}
    y,scores=y[keep],scores[keep]
    for point,t in cutoffs.items():
        predicted=scores>=t
        tn=int(sum((y==0)&~predicted));fp=int(sum((y==0)&predicted))
        tp=int(sum((y==1)&predicted));fn=int(sum((y==1)&~predicted))
        out["fixed"][point]=dict(fp=fp,tn=tn,tp=tp,fn=fn,fpr=fp/(fp+tn) if fp+tn else None,
                                 recall=tp/(tp+fn) if tp+fn else None)
    observable=[v["recall_1pct"] for v in retained.values() if v["recall_1pct"] is not None]
    out["macro_1pct_over_represented_families"]=float(np.mean(observable)) if observable else None
    out["families_represented"]=len(observable)
    if len(np.unique(y))==2:
        # All tied scores are included together at each empirical threshold.
        fpr,tpr,_=roc_curve(y,scores,drop_intermediate=False)
        out["common_fpr_diagnostic"]=[dict(budget=a,achieved=float(fpr[fpr<=a][-1]),
                                     recall=float(tpr[fpr<=a][-1])) for a in ROC_BUDGETS]
        out["standardized_pauc_0_01"]=float(roc_auc_score(y,scores,max_fpr=.01))
    return out

def normal_tail(scores, calibration, patterns, source_counts=None):
    patterns=np.asarray(patterns)
    if len(scores)!=len(patterns) or not len(scores):
        raise ValueError("Normal-score/identity alignment failed")
    _, inverse,n=np.unique(patterns,return_inverse=True,return_counts=True)
    per_row={"role_records":np.ones(len(scores)), "equal_observed_signatures":1/n[inverse]}
    if source_counts is not None:
        source_counts=np.asarray(source_counts)
        if len(source_counts)!=len(scores) or np.any(source_counts<n[inverse]):
            raise ValueError("Invalid occurrence weights")
        first=np.unique(patterns,return_index=True)[1]
        if np.any(source_counts != source_counts[first][inverse]):
            raise ValueError("Inconsistent archive multiplicity inside a signature")
        per_row["source_occurrences_of_observed_signatures"]=source_counts/n[inverse]
    rows=[]
    for q in TAIL_Q:
        t=float(np.quantile(calibration,q,method="higher"))
        hit=scores>=t
        rows.append(dict(calibration_quantile=q,cutoff=t,calibration_survival=float((calibration>=t).mean()),
                         survival={name:float(np.average(hit,weights=w)) for name,w in per_row.items()}))
    return {"normal_records":len(scores),"unique_observed_signatures":len(n),
            "sum_of_weights":{k:float(np.sum(v)) for k,v in per_row.items()},"tail":rows}

def reprojected_mask(data, role, cols):
    """Full vector equality on the selected post-review hard subspace, including signed zero."""
    reference=set()
    def rows(r):
        x=np.load(data/f"X_{r}.npy",mmap_mode="r",allow_pickle=False)
        for start in range(0,len(x),1024):
            block=np.ascontiguousarray(x[start:start+1024,cols],dtype=np.float32)
            if not np.isfinite(block).all():
                raise ValueError("Nonfinite model inputs")
            block[block==0]=0
            width=block.shape[1]*block.dtype.itemsize
            yield from (a.tobytes() for a in block.view(np.dtype((np.void,width))).ravel())
    for r in DEVELOPMENT+(EXPLORATORY if role=="confirmation" else []):
        reference.update(rows(r))
    return np.fromiter((x not in reference for x in rows(role)),dtype=bool)

def get_scores(model_dir,data,role,config,record,out):
    name=record["method"]
    xfile=data/f"X_{role}.npy"
    model_file=model_dir/name/f"candidate_{record['value']:.2f}.pt"
    scores_file=out/f"{name}_{role}_scores.npy"
    stamp_file=out/f"{name}_{role}_score_binding.json"
    binding={"x_sha256":digest(xfile),"checkpoint_sha256":record["checkpoint_sha256"],"method":name,
             "record_sha256":digest(model_file.with_suffix(".json")),"routine_sha256":digest(Path(__file__)),
             "torch":str(torch.__version__),"threads":torch.get_num_threads()}
    if stamp_file.exists() and scores_file.exists():
        prior=read(stamp_file)
        if prior["binding"] != binding or prior["scores_sha256"]!=digest(scores_file):
            raise ValueError(f"Cached score source or runtime changed {scores_file}")
        return np.load(scores_file)
    x=np.load(xfile,mmap_mode="r")
    if record["indices"] is not None: x=x[:,record["indices"]]
    view=_training_view(config)
    model=Autoencoder(record["width"],tuple(record["hidden"])).to(view.training.device)
    model.load_state_dict(torch.load(model_file,map_location=view.training.device,weights_only=True))
    scores,_=reconstruction_errors(model,x,view,record["weights"])
    if not np.isfinite(scores).all() or len(scores)!=len(x):
        raise ValueError("Invalid scored rows")
    with tempfile.NamedTemporaryFile(dir=out,delete=False) as f: np.save(f,scores)
    os.replace(f.name,scores_file)
    dump(stamp_file,dict(binding=binding,scores_sha256=digest(scores_file)))
    return scores

def role_pattern_ids(base,domain,role,y,ids):
    import pandas as pd
    frequency=base/"source-frequency"/f"{role}_normal_multiplicity.npz"
    if frequency.is_file():
        with np.load(frequency) as n:
            if not np.array_equal(ids[y==0],n["source_row_index"]):
                raise ValueError("Source frequency row-ID alignment failed")
            return n["pattern"],n["source_normal_records"]
    if role=="confirmation": f=base/f"{domain}_confirmation.csv.gz"
    else: f=base/f"{domain}_grouped_roles.csv.gz"
    cols=["Label","pattern_signature","source_row_index"]+([] if role=="confirmation" else ["role"])
    z=pd.read_csv(f,usecols=cols,dtype={"pattern_signature":str})
    if role!="confirmation": z=z[z.role==role]
    if not np.array_equal(ids,z.source_row_index) or not np.array_equal(y,z.Label):
        raise ValueError("Raw signature row-ID or label alignment failed")
    return z[z.Label==0].pattern_signature.to_numpy(),None

def main(args):
    base,unit,out=args.data,args.unit,args.out
    data=base/"arrays";domain=base.name;out.mkdir(exist_ok=True,parents=True)
    receipt=read(base/"arrays-receipt.json")
    if receipt["mismatches"] or receipt["development_hash_mismatches"]:
        raise ValueError("Unverified model input")
    binding=read(unit/"binding.json")
    config=replace(load_pilot_config(args.config),seed=binding["seed"])
    if digest(args.config)!=binding["soft_config"] or digest(data/"metadata.json")!=binding["metadata"]:
        raise ValueError("Source binding changed")
    torch.set_num_threads(binding["threads"])
    models=seal(unit,out)
    calibration={m:get_scores(unit,data,"threshold_calibration",config,c,out) for m,c in models.items()}
    for m,c in models.items():
        for name,alpha in [("1pct",.01),("5pct",.05)]:
            if fixed_fpr_threshold(calibration[m],alpha)!=c["thresholds"][name]:
                raise ValueError(f"{m} calibration scores do not reproduce post-review threshold")
    for role in args.roles:
        y=np.load(data/f"y_{role}.npy"); fam=np.load(data/f"attack_{role}.npy").astype(str)
        ids=np.load(data/f"source_row_index_{role}.npy")
        if np.unique(ids).size!=len(y): raise ValueError("Duplicate source row")
        patterns,frequency=role_pattern_ids(base,domain,role,y,ids)
        scored={m:get_scores(unit,data,role,config,c,out) if role!="threshold_calibration" else calibration[m]
                for m,c in models.items()}
        diagnostic={"provenance":"post-review retrained models", "domain":domain,"seed":config.seed,
                    "role":role,"source_row_id_sha256":digest(data/f"source_row_index_{role}.npy"),
                    "model_selection_sha256":digest(out/"core_seal.json"),
                    "models":{}, "normal_frequency_available":frequency is not None}
        masks={"all":np.ones(len(y),dtype=bool)}
        if role in EXPLORATORY+["confirmation"]:
            overlap=base/"input-overlap"
            report=read(overlap/"summary.json")
            key=f"hard_seed_{config.seed}"
            masks["full_input_novel"]=np.load(overlap/f"full_float32_{role}_unseen.npy")
            if report["representations"][key]["columns"]==models["hard"]["indices"]:
                masks["hard_input_novel"]=np.load(overlap/f"{key}_{role}_unseen.npy")
                diagnostic["hard_mask_source"]="historical support exactly equals selected refit support"
            else:
                masks["hard_input_novel"]=reprojected_mask(data,role,models["hard"]["indices"])
                diagnostic["hard_mask_source"]="recomputed on selected refit support"
            if any(mask.dtype!=bool or mask.shape!=y.shape for mask in masks.values()):
                raise ValueError("Invalid role mask")
            if np.any(masks["hard_input_novel"] & ~masks["full_input_novel"]):
                raise ValueError("Hard/full novelty inclusion failed")
            masks["common_novel"]=masks["full_input_novel"] & masks["hard_input_novel"]
        for m,c in models.items():
            metrics={}
            keep_keys=["all"] if len(masks)==1 else ["all", "hard_input_novel" if m=="hard" else "full_input_novel", "common_novel"]
            for key in keep_keys:
                metrics[key]=operating(y,fam,scored[m],masks[key],c["thresholds"])
            diagnostic["models"][m]=dict(thresholds=c["thresholds"],by_cohort=metrics,
                normal_tail=normal_tail(scored[m][y==0],calibration[m],patterns,frequency))
        dump(out/f"{role}.json",diagnostic)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ["data","unit","out","config"]: p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--roles",nargs="+",choices=["threshold_calibration",*EXPLORATORY,"confirmation"],
                   default=["threshold_calibration",*EXPLORATORY])
    main(p.parse_args())
