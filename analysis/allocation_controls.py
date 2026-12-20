"""Post-review matched allocation controls. Use with the frozen fiwae source on PYTHONPATH."""
import argparse
import hashlib
import json
import platform
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import sklearn
import torch
from sklearn.metrics import roc_auc_score

from fiwae.feature_importance import blend_with_uniform, estimate_feature_weights, load_feature_groups
from fiwae.metrics import binary_metrics, recall_by_attack_category
from fiwae.model import Autoencoder, parameter_count
from fiwae.netflow_baseline import _load_role, _training_view, fixed_fpr_threshold, load_pilot_config
from fiwae.netflow_feature_selection import adjusted_hidden_dims, load_retention_fractions, selected_feature_groups
from fiwae.netflow_fiw_pilot import load_weight_strengths
from fiwae.provenance import sha256
from fiwae.train_baseline import reconstruction_errors, train_model


def write_json(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        json.dump(value, f, allow_nan=False, sort_keys=True, indent=2)
        f.write("\n")
    Path(f.name).replace(path)


def permutation(names, domain, family, replicate):
    key = f"JISA-R1/v1/{domain}/{family}/{replicate}".encode("ascii")
    rng = np.random.Generator(np.random.PCG64(int.from_bytes(hashlib.sha256(key).digest()[:16], "big")))
    return [names[i] for i in rng.permutation(len(names))]


def group_allocation(groups, mass, strength):
    dimension = sum(map(len, groups.values()))
    ids = sorted(i for indices in groups.values() for i in indices)
    if ids != list(range(dimension)) or set(groups) != set(mass):
        raise ValueError("Incomplete or overlapping group allocation")
    weights = np.zeros(dimension, dtype=np.float64)
    for name, indices in groups.items():
        weights[indices] = mass[name] / len(indices)
    return blend_with_uniform((weights / weights.mean()).astype(np.float32), strength)


def fixed_budget(groups, mass, domain, family, rep):
    names = sorted(groups)
    if family == "uniform":
        return dict.fromkeys(names, 1.0)
    if family == "permuted":
        permuted = permutation(names, domain, "mass", rep)
        return {name: mass[other] for name, other in zip(names, permuted, strict=True)}
    if family == "random_support":
        order = permutation(names, domain, "support", rep)
        return {name: float(len(order) - i) for i, name in enumerate(order)}
    return mass


def summary(y, names, s, thresholds):
    if np.unique(y).size != 2:
        raise ValueError("Binary evaluation requires both classes")
    return {
        "n": len(y), "n_normal": int(sum(y == 0)), "n_attack": int(sum(y == 1)),
        "at_threshold": {key: binary_metrics(y, s, t) for key, t in thresholds.items()},
        "pauc_standardized_1pct": float(roc_auc_score(y, s, max_fpr=.01)),
        "families_1pct": recall_by_attack_category(y, names, s, thresholds["1pct"]),
    }


def projected(features, indices):
    return features if indices is None else features[:, indices]


def run(args):
    domain = args.domain or args.data.name
    config = replace(load_pilot_config(args.soft_config), seed=args.seed)
    groups = {k: v for k, v in load_feature_groups(args.data).items() if v}
    fit = _load_role(args.data, "ae_train")
    calibration = _load_role(args.data, "threshold_calibration")
    dev = _load_role(args.data, "validation")
    if np.any(fit[1] != 0) or np.any(calibration[1] != 0):
        raise ValueError("Training and calibration require normal observations")
    out = args.out / domain / f"seed_{args.seed}"
    out.mkdir(parents=True, exist_ok=True)
    # Bind the four non-test roles before fitting or reusing a candidate.
    roles = ["ae_train", "feature_weight", "threshold_calibration", "validation"]
    inputs = {f"{kind}_{r}": sha256(args.data / f"{kind}_{r}.npy") for r in roles for kind in ["X", "y"]}
    fingerprint = {
        "fit_inputs": inputs, "metadata": sha256(args.data / "metadata.json"),
        "soft_config": sha256(args.soft_config), "hard_config": sha256(args.hard_config),
        "script": sha256(Path(__file__)), "python": platform.python_version(),
        "torch": str(torch.__version__), "numpy": np.__version__, "sklearn": sklearn.__version__,
        "primary_only": args.primary_only, "threads": torch.get_num_threads(), "device": config.device, "seed": args.seed,
    }
    binding = out / "binding.json"
    if binding.exists() and json.loads(binding.read_text()) != fingerprint:
        raise ValueError(f"Existing run has different inputs or environment: {out}")
    write_json(binding, fingerprint)
    weight_file = out / "rf_mass.json"
    if not weight_file.exists():
        x, y, _ = _load_role(args.data, "feature_weight")
        learned = estimate_feature_weights(x, y, groups, "random_forest", args.seed, .05)
        write_json(weight_file, learned.semantic)
    mass = json.loads(weight_file.read_text())

    # A selection manifest is sealed before any test role is evaluated.
    methods = [("ordinary", 0), ("rf", 0), ("uniform", 0), ("hard", 0), ("score_only", 0)]
    methods += [(family, rep) for rep in range(1, 6) for family in ("permuted", "random_support")]
    if args.primary_only:
        methods = [(family, rep) for family, rep in methods if family in {"ordinary", "rf", "hard"}]
    selected = {}
    for family, rep in methods:
        name = family if rep == 0 else f"{family}_{rep}"
        root = out / name
        root.mkdir(exist_ok=True)
        assignment = fixed_budget(groups, mass, domain, family, rep)
        hard = family in {"hard", "random_support"}
        grid = load_retention_fractions(args.hard_config) if hard else load_weight_strengths(args.soft_config)
        if family == "ordinary":
            grid = [0.]
        candidates = []
        for value in grid:
            model_file = root / f"candidate_{value:.2f}.pt"
            record_file = model_file.with_suffix(".json")
            if record_file.exists() and model_file.exists():
                record = json.loads(record_file.read_text())
                if sha256(model_file) != record["checkpoint_sha256"]:
                    raise ValueError(f"Corrupt checkpoint {model_file}")
                candidates.append(record)
                continue
            indices = weights = None
            support = sorted(groups)
            view = _training_view(config)
            if hard:
                support, indices = selected_feature_groups(assignment, groups, value)
                view.model.hidden_dims = adjusted_hidden_dims(config.hidden_dims, len(indices))
            elif family != "ordinary":
                weights = group_allocation(groups, assignment, value)
            width = fit[0].shape[1] if indices is None else len(indices)
            if family == "score_only":
                model = Autoencoder(width, view.model.hidden_dims)
                model.load_state_dict(torch.load(out / "ordinary/candidate_0.00.pt", map_location="cpu"))
                training = {"fit": "ordinary/candidate_0.00.pt"}
            else:
                model, _, training = train_model(projected(fit[0], indices), view, weights)
            cal_scores, _ = reconstruction_errors(model, projected(calibration[0], indices), view, weights)
            thresholds = {f"{int(alpha * 100)}pct": fixed_fpr_threshold(cal_scores, alpha)
                          for alpha in config.target_false_positive_rates}
            scores, _ = reconstruction_errors(model, projected(dev[0], indices), view, weights)
            metrics = binary_metrics(dev[1], scores, thresholds["1pct"])
            temporary = model_file.with_suffix(".partial")
            torch.save(model.state_dict(), temporary)
            temporary.replace(model_file)
            record = {
                "method": name, "value": value, "width": width, "support": support,
                "indices": None if indices is None else indices.tolist(),
                "weights": None if weights is None else weights.tolist(),
                "parameters": parameter_count(model), "hidden": list(view.model.hidden_dims),
                "development": metrics, "thresholds": thresholds, "training": training,
                "checkpoint_sha256": sha256(model_file),
            }
            write_json(record_file, record)
            candidates.append(record)
            print(domain, args.seed, name, value, "fitted", flush=True)
        best = max(candidates, key=lambda c: (c["development"]["recall"],
                   c["development"]["average_precision"], -c["value"]))
        selected[name] = best["value"]
    write_json(out / "selected.json", selected)
    for role in ["test_balanced", "test_natural"]:
        x, y, attacks = _load_role(args.data, role)
        test_binding = {k: sha256(args.data / f"{k}_{role}.npy") for k in ["X", "y", "attack"]}
        for name, best in selected.items():
            root = out / name
            # All three hard budgets on the balanced track allow a matched-K comparison.
            grid = load_retention_fractions(args.hard_config) if role == "test_balanced" and (
                name == "hard" or name.startswith("random_support_")) else [best]
            for value in grid:
                base = root / f"candidate_{value:.2f}"
                metrics_file = root / f"{role}_{value:.2f}.json"
                scores_file = root / f"{role}_{value:.2f}.npy"
                if metrics_file.exists() and scores_file.exists():
                    old = json.loads(metrics_file.read_text())
                    if old["test_inputs"] != test_binding or old["scores_sha256"] != sha256(scores_file):
                        raise ValueError(f"Test input or scores changed: {metrics_file}")
                    continue
                record = json.loads(Path(str(base) + ".json").read_text())
                view = _training_view(config)
                view.model.hidden_dims = tuple(record["hidden"])
                model = Autoencoder(record["width"], view.model.hidden_dims)
                model.load_state_dict(torch.load(Path(str(base) + ".pt"), map_location="cpu"))
                scores, _ = reconstruction_errors(model, projected(x, record["indices"]), view, record["weights"])
                np.save(scores_file, scores)
                result = summary(y, attacks, scores, record["thresholds"])
                result.update(test_inputs=test_binding, scores_sha256=sha256(scores_file), selected=value == best)
                write_json(metrics_file, result)
    write_json(out / "complete.json", {"selected": selected, "fit_binding_sha256": sha256(binding)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary-only", action="store_true", help="Run ordinary, RF-weighted and RF-selected AEs only")
    parser.add_argument("--domain", help="Domain identity when a dataset is stored in a directory named arrays")
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--soft-config", required=True, type=Path)
    parser.add_argument("--hard-config", required=True, type=Path)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--threads", type=int, default=1)
    args = parser.parse_args()
    torch.set_num_threads(args.threads)
    run(args)
