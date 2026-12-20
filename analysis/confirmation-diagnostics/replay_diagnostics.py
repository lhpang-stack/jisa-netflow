"""Diagnostic slicing of the historical selected fits replayed with archived configuration."""
import argparse
import json
from pathlib import Path

import numpy as np
import torch
from fiwae.confirmation_guardrails import score_frozen_checkpoint
from fiwae.confirmation_pipeline import _model_metrics
from fiwae.metrics import binary_metrics
from score_diagnostics import EXPLORATORY, digest, dump, normal_tail, operating, read, role_pattern_ids

METHODS={"ordinary":"ordinary_ae","rf":"gc_fiw","hard":"hard_selection_ae"}
ORIGINAL={"ordinary":"pilot","rf":"group_conserving_fiw","hard":"feature_selection"}

def evaluate(args,seed,role):
    base=args.data; domain=base.name; data=base/"arrays"
    ids=np.load(data/f"source_row_index_{role}.npy"); fam=np.load(data/f"attack_{role}.npy").astype(str)
    y=np.load(data/f"y_{role}.npy")
    if not (len(y)==len(ids)==len(fam)==len(np.unique(ids))):
        raise ValueError("Invalid role ordering")
    p,frequency=role_pattern_ids(base,domain,role,y,ids)
    masks={"all":np.ones(len(y),dtype=bool)}
    if role!="threshold_calibration":
        over=base/"input-overlap"
        summary=read(over/"summary.json")
        # Exact projected novelty was calculated against every development role
        # for exploration, and against all six earlier roles for confirmation.
        for label,key in [("full", "full_float32"),("hard",f"hard_seed_{seed}")]:
            masks[label]=np.load(over/f"{key}_{role}_unseen.npy")
            if masks[label].dtype!=bool or masks[label].shape!=y.shape:
                raise ValueError("Misaligned projection mask")
        if np.any(masks["hard"] & ~masks["full"]): raise ValueError("Inconsistent novelty masks")
        masks["common_novel"]=masks["hard"] & masks["full"]
    unit=args.replay/domain/f"seed_{seed}"
    root=args.out/domain/f"seed_{seed}"
    root.mkdir(parents=True,exist_ok=True)
    record={"domain":domain,"seed":seed,"role":role,"normal_frequency_available":frequency is not None,
            "source_row_id_sha256":digest(data/f"source_row_index_{role}.npy"),"models":{}}
    model_bindings={}
    archive_file=args.replay/domain/f"{domain}_scores.npz"
    packed_receipt=args.replay/domain/"score-receipt.json"
    packed=(role=="confirmation" and packed_receipt.exists())
    if role=="confirmation":
        old_summary=read(args.history/"netflow_v2_confirmation_0063"/"confirmation_metrics.json")
        previous=next(x for x in old_summary["datasets"] if x["dataset_id"]==domain)
        if packed:
            receipt=read(packed_receipt)
            actual_hash=digest(archive_file)
            if actual_hash!=receipt.get("portable_sha256", receipt["score_sha256"]) or receipt["target_sha256"]!=previous["scores_sha256"]:
                raise ValueError("Packed replay provenance differs")
            with np.load(archive_file) as z:
                if not all(np.array_equal(z[k],v) for k,v in [("source_row_index",ids),("labels",y),("attacks",fam)]):
                    raise ValueError("Packed replay arrays differ from role order")
            record["score_archive_byte_identical"]=actual_hash==previous["scores_sha256"]
    exact_dir=getattr(args,"exact_archives",None)
    exact=None
    if role=="confirmation":
        if exact_dir:
            exact=exact_dir/f"{domain}_historical_strings.npz"
        elif packed and "historical_file" in receipt:
            exact=args.replay/domain/receipt["historical_file"]
    if exact is not None:
        if digest(exact)!=previous["scores_sha256"]: raise ValueError("Historical score archive digest mismatch")
        with np.load(exact,allow_pickle=False) as z:
            if not np.array_equal(z["source_row_index"],ids) or not np.array_equal(z["labels"],y):
                raise ValueError("Exact score package ordering differs from restored data")
        record["portable_score_archive_byte_identical"]=record.get("score_archive_byte_identical")
        record["score_archive_byte_identical"]=True
        record["historical_score_archive_sha256"]=previous["scores_sha256"]
    for short,name in METHODS.items():
        loc=unit/name
        fit=read(loc/"fit-receipt.json")
        if fit["method"]!=name or fit["domain"]!=domain or fit["seed"]!=seed or digest(loc/"model.pt")!=fit["model_sha256"]:
            raise ValueError("Invalid selected checkpoint")
        orig_path=args.history/f"netflow_v2_{ORIGINAL[short]}"/domain/f"seed_{seed}"/"metrics.json"
        if digest(orig_path)!=fit["original_metrics_sha256"]: raise ValueError("Historical metrics binding")
        old=read(orig_path)
        if short=="hard" and role!="threshold_calibration":
            if summary["representations"][f"hard_seed_{seed}"]["columns"]!=old["selected_encoded_indices"]:
                raise ValueError("Hard support differs from mask definition")
        thresholds={f"{k}pct":old["thresholds"][f"fixed_fpr_{k}pct"] for k in [1,5]}
        cal=np.load(loc/"threshold_calibration_scores.npy")
        model_bindings[short]=digest(loc/"fit-receipt.json")
        if role=="confirmation":
            if exact:
                with np.load(exact,allow_pickle=False) as z: scores=z[f"{name}__seed_{seed}"]
                origin="numeric member of byte-identical original confirmation score archive"
            elif packed:
                with np.load(archive_file) as z: scores=z[f"{name}__seed_{seed}"]
                origin="byte-identical original confirmation score archive" if record["score_archive_byte_identical"] else "regenerated confirmation score archive"
            else:
                torch.set_num_threads(fit["threads"])
                scores=score_frozen_checkpoint(np.load(data/"X_confirmation.npy",mmap_mode="r"),
                                               checkpoint_path=loc/"model.pt",method=name,batch_size=4096)
                origin="regenerated confirmation scores, whole-archive hash not yet checked"
            old_unit=next(x for x in previous["models"] if (x["method"],x["seed"])==(name,seed))
            matched=_model_metrics(y,fam,scores,old_unit["thresholds"])==old_unit["metrics"]
        else:
            sfile=loc/f"{role}_scores.npy"
            scores=np.load(sfile)
            origin="post-review replay of archived fit decisions"
            if role=="threshold_calibration":
                matched=all(np.quantile(scores,1-a,method="higher")==thresholds[f"{k}pct"] for k,a in [(1,.01),(5,.05)])
            else:
                matched=all(binary_metrics(y,scores,thresholds[f"{k}pct"])==old["evaluation"][role][f"fixed_fpr_{k}pct"]
                            for k in [1,5])
        if scores.shape!=y.shape or not np.isfinite(scores).all(): raise ValueError("Invalid scores")
        subsets={"all":operating(y,fam,scores,masks["all"],thresholds)}
        if role!="threshold_calibration":
            own="hard" if short=="hard" else "full"
            subsets[f"{own}_input_novel"]=operating(y,fam,scores,masks[own],thresholds)
            subsets["common_novel"]=operating(y,fam,scores,masks["common_novel"],thresholds)
        record["models"][short]={"score_origin":origin,"all_checked_historical_summaries_exact":matched,
            "historical_cutoff_recovery":fit["threshold_matches"],"thresholds":thresholds,
            "normal_tail":normal_tail(scores[y==0],cal,p,frequency),
            "by_cohort":subsets}
    import hashlib
    record["model_selection_sha256"]=hashlib.sha256(json.dumps(model_bindings,sort_keys=True).encode()).hexdigest()
    record["provenance"]="historical selected fit reconstruction, per-method and per-role verification recorded"
    dump(root/(role+".json"),record)
    print(domain,seed,role,[(k,v["all_checked_historical_summaries_exact"]) for k,v in record["models"].items()],flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ["replay","data","history","out"]: p.add_argument("--"+name,required=True,type=Path)
    p.add_argument("--exact-archives",type=Path)
    p.add_argument("--seeds",type=int,nargs="+",required=True)
    p.add_argument("--roles",nargs="+",required=True,choices=["threshold_calibration",*EXPLORATORY,"confirmation"])
    args=p.parse_args()
    for seed in args.seeds:
        for role in args.roles: evaluate(args,seed,role)
