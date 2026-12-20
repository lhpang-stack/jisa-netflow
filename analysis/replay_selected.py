"""Reconstruct historical selected fits with archived decisions, then verify score bytes separately."""
import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from allocation_controls import write_json, group_allocation
from fiwae.confirmation_guardrails import score_frozen_checkpoint
from fiwae.confirmation_pipeline import _model_metrics, _portable_string_array
from fiwae.feature_importance import load_feature_groups
from fiwae.netflow_baseline import _training_view, _load_role, fixed_fpr_threshold, load_pilot_config
from fiwae.provenance import sha256
from fiwae.train_baseline import train_model, reconstruction_errors


FAMILIES = {"ordinary_ae": "pilot", "gc_fiw": "group_conserving_fiw",
            "hard_selection_ae": "feature_selection"}
CONFIGS = {"ordinary_ae": "pilot", "gc_fiw": "group_conserving_fiw",
           "hard_selection_ae": "feature_selection"}


def fit(args):
    a = args.data / args.domain / "arrays"
    receipt = json.loads((a.parent / "arrays-receipt.json").read_text())
    if receipt["mismatches"] or receipt["development_hash_mismatches"]:
        raise ValueError("Historical input checks failed")
    train_x, train_y, _ = _load_role(a, "ae_train")
    if np.any(train_y != 0):
        raise ValueError("Non-normal training data")
    groups = {n: g for n, g in load_feature_groups(a).items() if g}
    for method, historical in FAMILIES.items():
        root = args.out / args.domain / f"seed_{args.seed}" / method
        root.mkdir(parents=True, exist_ok=True)
        record = args.history / f"netflow_v2_{historical}" / args.domain / f"seed_{args.seed}" / "metrics.json"
        old = json.loads(record.read_text())
        config_path = args.configs / f"netflow_v2_{CONFIGS[method]}.toml"
        if sha256(config_path) != old["config_sha256"]:
            raise ValueError(f"Configuration differs for {method}")
        cached = root / "fit-receipt.json"
        if cached.exists():
            checked = json.loads(cached.read_text())
            if checked["original_metrics_sha256"] != sha256(record) or checked["model_sha256"] != sha256(root / "model.pt"):
                raise ValueError("Inconsistent previously restored candidate")
            continue
        view = _training_view(replace(load_pilot_config(config_path), seed=args.seed))
        view.model.hidden_dims = tuple(old["model"]["hidden_dims"])
        indices = np.asarray(old["selected_encoded_indices"], dtype=np.int64) if method == "hard_selection_ae" else None
        weights = group_allocation(groups, old["semantic_feature_weights"], old["selected_strength"]) if method == "gc_fiw" else None
        x = train_x if indices is None else train_x[:, indices]
        model, _, training = train_model(x, view, weights)
        checkpoint = dict(state_dict=model.state_dict(), input_dim=old["model"]["input_dim"],
                          hidden_dims=old["model"]["hidden_dims"])
        if method == "hard_selection_ae":
            checkpoint["selected_indices"] = indices
        if method == "gc_fiw":
            checkpoint["weights"] = weights
        checkpoint["seed"] = args.seed
        torch.save(checkpoint, root / "model.pt")
        matches = {}
        for role in ["threshold_calibration","validation","test_balanced","test_natural"]:
            rx, y, _ = _load_role(a, role)
            values, _ = reconstruction_errors(model, rx if indices is None else rx[:, indices], view, weights)
            np.save(root / f"{role}_scores.npy", values)
            if role == "threshold_calibration":
                if np.any(y != 0):
                    raise ValueError("Non-normal calibration")
                thresholds = {k: fixed_fpr_threshold(values, v) for k, v in
                              [("fixed_fpr_1pct", .01), ("fixed_fpr_5pct", .05)]}
                matches = {k: v == old["thresholds"][k] for k, v in thresholds.items()}
        result = dict(method=method, domain=args.domain, seed=args.seed,
                      historical_selection=old.get("selected_candidate"),
                      original_metrics_sha256=sha256(record), model_sha256=sha256(root/"model.pt"),
                      training=training, thresholds=thresholds, threshold_matches=matches,
                      threads=torch.get_num_threads())
        write_json(cached, result)
        print(args.domain, args.seed, method, matches, flush=True)


def pack(args):
    ds = args.domain
    base = args.data / ds
    record = args.history / "netflow_v2_confirmation_0063/confirmation_metrics.json"
    old = next(v for v in json.loads(record.read_text())["datasets"] if v["dataset_id"] == ds)
    data = base / f"{ds}_confirmation.csv.gz"
    expected = {"nf_cse_cic_ids2018_v2":"7a30d4f323112058be6ae3ccb4b9a749e54991c9309ca06f426e91182395d1b0",
                "nf_ton_iot_v2":"b9da7235b2eebc954c2b77ac7f199f494c1a69dd9480117491d004e82bee271a"}
    if sha256(base / f"{ds}_selection.csv") != expected[ds]:
        raise ValueError("Original membership has not been verified")
    f = pd.read_csv(data, dtype={"pattern_signature":str}, low_memory=False)
    a = base/"arrays"
    x = np.load(a/"X_confirmation.npy", mmap_mode="r")
    if not np.array_equal(f["source_row_index"], np.load(a/"source_row_index_confirmation.npy")):
        raise ValueError("Confirmation row order mismatch")
    labels = f.Label.to_numpy(dtype=np.int64)
    attacks = _portable_string_array(f.Attack)
    values = dict(labels=labels, attacks=attacks, raw_attacks=_portable_string_array(f.RawAttack),
                  source_row_index=f.source_row_index.to_numpy(dtype=np.int64))
    receipts = []
    for unit in old["models"]:
        m, s = unit["method"], unit["seed"]
        root = args.out / ds / f"seed_{s}" / m
        rec = json.loads((root/"fit-receipt.json").read_text())
        if sha256(root/"model.pt") != rec["model_sha256"]:
            raise ValueError("Recreated model no longer matches its receipt")
        scores = score_frozen_checkpoint(x, checkpoint_path=root/"model.pt", method=m, batch_size=4096)
        values[f"{m}__seed_{s}"] = scores
        metrics = _model_metrics(labels, attacks, scores, unit["thresholds"])
        receipts.append(dict(method=m, seed=s, both_cutoffs_match=all(rec["threshold_matches"].values()),
                             all_historical_metrics_match=metrics == unit["metrics"]))
    target = args.out / ds / f"{ds}_scores.npz"
    np.savez_compressed(target, **values)
    # The later portable representation above is convenient for pickle-free reading.
    # The original writer used object arrays for its two text columns.
    values["attacks"] = f.Attack.astype(str).to_numpy()
    values["raw_attacks"] = f.RawAttack.astype(str).to_numpy()
    legacy = target.with_name(f"{ds}_historical_scores.npz")
    np.savez_compressed(legacy, **values)
    got = sha256(legacy)
    summary = dict(dataset=ds, rows=len(f), csv_sha_matches=sha256(data)==old["data_sha256"],
                   historical_file=legacy.name, portable_file=target.name, portable_sha256=sha256(target),
                   score_sha256=got, target_sha256=old["scores_sha256"],
                   score_bytes_match=got==old["scores_sha256"], unit_checks=receipts)
    write_json(target.parent/"score-receipt.json", summary)
    if not (summary["csv_sha_matches"] and summary["score_bytes_match"] and
            all(r["both_cutoffs_match"] and r["all_historical_metrics_match"] for r in receipts)):
        raise ValueError(f"Historical replay failed verification for {ds}")
    print(ds, "confirmation NPZ historical SHA match:", summary["score_bytes_match"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["fit","pack"])
    for item in ["configs","data","history","out"]:
        parser.add_argument("--"+item, type=Path, required=True)
    parser.add_argument("--domain", required=True)
    parser.add_argument("--seed", type=int, default=20260827)
    args = parser.parse_args()
    torch.set_num_threads(4)
    if args.phase == "fit":
        fit(args)
    else:
        pack(args)
