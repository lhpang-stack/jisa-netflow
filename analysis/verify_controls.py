"""Independently check the fit budget, selected candidates and allocation identities of a control run."""
import argparse
import json
from pathlib import Path

import numpy as np
import torch

from fiwae.feature_importance import load_feature_groups
from fiwae.provenance import sha256
from allocation_controls import fixed_budget
from summarize_controls import ARMS


def read(path):
    return json.loads(path.read_text())


def verify(unit, arrays):
    selected = read(unit / "selected.json")
    binding = read(unit / "binding.json")
    completion = read(unit / "complete.json")
    if set(selected) != set(ARMS) or completion["selected"] != selected:
        raise ValueError("Invalid selected arms")
    if completion["fit_binding_sha256"] != sha256(unit / "binding.json") or binding["threads"] != 1:
        raise ValueError("Different training binding")
    for key, expected in binding["fit_inputs"].items():
        if sha256(arrays / f"{key}.npy") != expected:
            raise ValueError(key)
    mass = read(unit / "rf_mass.json")
    groups = {k:v for k,v in load_feature_groups(arrays).items() if v}
    if set(mass) != set(groups):
        raise ValueError("Incomplete RF mass")
    d = sum(map(len, groups.values()))
    domain = unit.parent.name
    ordinary_state = torch.load(unit / "ordinary/candidate_0.00.pt", weights_only=True, map_location="cpu")
    n_records = 0
    for arm, choice in selected.items():
        folder = unit / arm
        name, sep, num = arm.rpartition("_")
        family, rep = (name, int(num)) if sep and num.isdecimal() else (arm, 0)
        allocation = fixed_budget(groups, mass, domain, family, rep)
        hard = family in {"hard", "random_support"}
        levels = [.25, .5, .75] if hard else ([0.] if arm == "ordinary" else [.25, .5, 1.])
        rank = sorted(allocation, key=lambda k:(-allocation[k], k))
        if family=="permuted" and sorted(allocation.values()) != sorted(mass.values()):
            raise ValueError("Permutation changed the multiset")
        records = []
        for level in levels:
            prefix = folder / f"candidate_{level:.2f}.pt"
            r = read(prefix.with_suffix(".json"))
            if sha256(prefix) != r["checkpoint_sha256"] or (r["value"],r["method"]) != (level,arm):
                raise ValueError(str(prefix))
            if hard:
                expected = rank[:int(np.ceil(level*len(groups)))]
                idx = sorted(i for g in expected for i in groups[g])
                if set(r["support"])!=set(expected) or r["indices"]!=idx or r["width"]!=len(idx):
                    raise ValueError(f"Support mismatch {prefix}")
            elif arm != "ordinary":
                weights = np.asarray(r["weights"])
                observed = np.array([weights[v].sum()/weights.sum() for v in groups.values()])
                total = sum(allocation.values())
                target = [(1-level)*len(v)/d + level*allocation[g]/total for g,v in groups.items()]
                np.testing.assert_allclose(observed, target, atol=1e-7, rtol=1e-6)
            state = torch.load(prefix, weights_only=True, map_location="cpu")
            if sum(t.numel() for t in state.values()) != r["parameters"]:
                raise ValueError(f"Parameter count {prefix}")
            if arm=="score_only" and (state.keys()!=ordinary_state.keys() or
                                      any(not torch.equal(state[k], ordinary_state[k]) for k in state)):
                raise ValueError(f"Score-only model changed {prefix}")
            records.append(r)
        best = max(records,key=lambda r:(r["development"]["recall"],r["development"]["average_precision"],-r["value"]))
        if choice!=best["value"]:
            raise ValueError(f"Development winner changed for {arm}")
        n_records += len(records)
    if n_records != 43:
        raise ValueError(f"Unexpected candidate total {n_records}")
    return dict(domain=domain, seed=binding["seed"], arms=len(selected), checked_candidates=n_records,
                fit_binding_sha256=completion["fit_binding_sha256"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--unit",required=True,type=Path)
    p.add_argument("--arrays",required=True,type=Path)
    a=p.parse_args()
    print(json.dumps(verify(a.unit,a.arrays)))
