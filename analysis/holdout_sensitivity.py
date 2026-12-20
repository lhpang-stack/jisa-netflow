"""Sensitivity of originally selected fits to excluding exact optimizer-input repeats from early stopping."""
import argparse
import csv
import json
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch
from sklearn.model_selection import train_test_split

from allocation_controls import group_allocation, write_json
from replay_selected import CONFIGS
from fiwae import train_baseline as training
from fiwae.feature_importance import load_feature_groups
from fiwae.netflow_baseline import _training_view, fixed_fpr_threshold, load_pilot_config
from fiwae.provenance import sha256
from fiwae.metrics import binary_metrics

sys.path.insert(0,str(Path(__file__).parent/"identity"))
from overlap_audit import encoded_blocks, exact_codes


def run(args):
    with args.counts.open() as f:
        eligible=[r for r in csv.DictReader(f) if r["representation"]=="hard"
                  and 2*int(r["holdout_rows_with_training_match"])>=int(r["holdout_rows"])]
    for row in eligible:
        ds,seed=row["domain"],int(row["seed"])
        base=args.data/ds
        unit=args.out/ds/f"seed_{seed}"
        unit.mkdir(exist_ok=True,parents=True)
        arrays=base/"arrays"
        train=np.load(arrays/"X_ae_train.npy",mmap_mode="r")
        calibration=np.load(arrays/"X_threshold_calibration.npy",mmap_mode="r")
        if np.any(np.load(arrays/"y_ae_train.npy")) or np.any(np.load(arrays/"y_threshold_calibration.npy")):
            raise ValueError("Non-normal fitting input")
        groups={k:v for k,v in load_feature_groups(arrays).items() if v}
        fitted={}
        decisions={}
        for method,family in CONFIGS.items():
            old_path=args.history/f"netflow_v2_{family}"/ds/f"seed_{seed}"/"metrics.json"
            old=json.loads(old_path.read_text())
            config_path=args.configs/f"netflow_v2_{family}.toml"
            if sha256(config_path)!=old["config_sha256"]:raise ValueError("Configuration digest mismatch")
            view=_training_view(replace(load_pilot_config(config_path),seed=seed))
            view.model.hidden_dims=tuple(old["model"]["hidden_dims"])
            indices=old.get("selected_encoded_indices") if method=="hard_selection_ae" else None
            x=train if indices is None else train[:,indices]
            weights=group_allocation(groups,old["semantic_feature_weights"],old["selected_strength"]) if method=="gc_fiw" else None
            codes=exact_codes({"fit":encoded_blocks(train,indices)})["fit"]
            opt,hold=train_test_split(np.arange(len(x)),test_size=view.training.ae_holdout_fraction,random_state=seed,shuffle=True)
            keep=hold[~np.isin(codes[hold],codes[opt])]
            if method=="hard_selection_ae" and len(hold)-len(keep)!=int(row["holdout_rows_with_training_match"]):
                raise ValueError("Target population differs")
            if not len(keep):raise ValueError("Empty evaluation holdout")
            def preserved_split(all_rows,*,test_size,random_state,shuffle):
                if not np.array_equal(all_rows,np.arange(len(x))) or test_size!=.15 or random_state!=seed or not shuffle:
                    raise ValueError("Unexpected training split request")
                return opt,keep
            with patch.object(training,"train_test_split",preserved_split):
                model,_,details=training.train_model(x,view,weights)
            cal,_=training.reconstruction_errors(model,calibration if indices is None else calibration[:,indices],view,weights)
            cutoffs={k:fixed_fpr_threshold(cal,a) for k,a in [("fixed_fpr_1pct",.01),("fixed_fpr_5pct",.05)]}
            name=unit/f"{method}.pt"
            torch.save(model.state_dict(),name)
            decisions[method]=dict(original_metrics_sha256=sha256(old_path),new_checkpoint_sha256=sha256(name),
                                   original_thresholds=old["thresholds"],thresholds=cutoffs,training=details,
                                   n_optimized=len(opt),n_holdout=len(hold),n_holdout_novel=len(keep))
            fitted[method]=(model,indices,view,weights)
        write_json(unit/"fit-decisions.json",decisions)
        y=np.load(arrays/"y_test_balanced.npy")
        z=np.load(arrays/"X_test_balanced.npy",mmap_mode="r")
        cohort=np.load(base/"input-overlap"/f"hard_seed_{seed}_test_balanced_unseen.npy")
        cohort &=np.load(base/"input-overlap/full_float32_test_balanced_unseen.npy")
        results={}
        for name,(model,idx,view,weights) in fitted.items():
            scores,_=training.reconstruction_errors(model,z if idx is None else z[:,idx],view,weights)
            previous=np.load(args.replay/ds/f"seed_{seed}"/name/"test_balanced_scores.npy")
            summary={}
            for sub,mask in [("all",np.ones(len(y),bool)),("common_novel",cohort)]:
                summary[sub]=dict(n=len(y[mask]),n_attack=int(y[mask].sum()),n_normal=int((y[mask]==0).sum()))
                for alpha,th in decisions[name]["thresholds"].items():
                    summary[sub][alpha]=dict(revised=binary_metrics(y[mask],scores[mask],th),
                                             original=binary_metrics(y[mask],previous[mask],decisions[name]["original_thresholds"][alpha]))
            results[name]=summary
        write_json(unit/"evaluation.json",dict(domain=ds,seed=seed,fit_binding=sha256(unit/"fit-decisions.json"),methods=results))
        print(ds,seed,"verified",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ["counts","history","configs","data","replay","out"]:p.add_argument("--"+k,type=Path,required=True)
    torch.set_num_threads(4)
    run(p.parse_args())
