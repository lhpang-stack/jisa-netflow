"""Evaluate the selected control arms on representation-matched unexposed test cohorts."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from fiwae.provenance import sha256
from summarize_controls import ARMS

sys.path.insert(0, str(Path(__file__).parent / "identity"))
from purified_eval import DEV, TEST, cohort, masks, summarize


def read(path):
    return json.loads(path.read_text())


def evaluate(arrays, unit):
    selected = read(unit / "selected.json")
    receipt = read(unit / "complete.json")
    if selected != receipt["selected"] or set(selected) != set(ARMS):
        raise ValueError("Selection and completion disagree")
    if sha256(unit / "binding.json") != receipt["fit_binding_sha256"]:
        raise ValueError("Fit binding changed")
    inputs = {r: np.load(arrays / f"X_{r}.npy", mmap_mode="r") for r in DEV + TEST}
    families = {r: np.load(arrays / f"attack_{r}.npy") for r in TEST}
    labels = {r: np.load(arrays / f"y_{r}.npy") for r in TEST}
    checks = {r: {k: sha256(arrays / f"{k}_{r}.npy") for k in ("X", "attack", "y")} for r in TEST}
    candidates, scores, cohorts = {}, {}, {}
    seen = {}
    for arm, value in selected.items():
        prefix = unit / arm
        candidate = read(prefix / f"candidate_{value:.2f}.json")
        candidates[arm] = candidate
        columns = candidate["indices"]
        key = None if columns is None else tuple(columns)
        if key not in seen:
            seen[key] = masks(inputs, key, {r: DEV for r in TEST})
        cohorts[arm] = seen[key]
        for r in TEST:
            score_path = prefix / f"{r}_{value:.2f}.npy"
            outcome = read(score_path.with_suffix(".json"))
            if (not outcome["selected"] or checks[r] != outcome["test_inputs"]
                    or outcome["scores_sha256"] != sha256(score_path)):
                raise ValueError(f"Input or score mismatch for {r}, {arm}")
            scores[arm, r] = np.load(score_path)
    rows = []
    soft = ["rf", "ordinary", "uniform", "score_only", *[f"permuted_{i}" for i in range(1, 6)]]
    for r in TEST:
        comparisons = [("shared_full_input", soft)]
        comparisons.extend((f"hard_pair_{i}", ["hard", f"random_support_{i}"]) for i in range(1, 6))
        for label, arms in comparisons:
            keep = np.logical_and.reduce([cohorts[a][r] for a in arms])
            y, f = labels[r][keep], families[r][keep]
            performances = {}
            for a in arms:
                performances[a] = {k: summarize(y, scores[a, r][keep], f, threshold)
                                   for k, threshold in candidates[a]["thresholds"].items()}
            rows.append(dict(role=r, comparison=label, population=cohort(keep, labels[r], families[r]),
                             performances=performances))
    return dict(domain=unit.parent.name, seed=int(unit.name.split("_")[1]), selected=selected, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("arrays", "unit", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    result = evaluate(args.arrays, args.unit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(".partial")
    tmp.write_text(json.dumps(result, allow_nan=False, indent=2) + "\n")
    tmp.replace(args.out)
