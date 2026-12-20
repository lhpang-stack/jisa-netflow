"""Reconstruct the old per-column flooring audit from the 20 archived floored group vectors."""
import argparse
import json
from pathlib import Path

import numpy as np


# Published domain medians in the 2026-08-29 read-only audit (rounded).
ORIGINAL = {"nf_bot_iot_v2": (.3650,.8775,36.27), "nf_cse_cic_ids2018_v2": (.5865,.8207,40.98),
            "nf_ton_iot_v2": (.7570,.6156,100.93), "nf_unsw_nb15_v2": (.4871,.8388,18.02)}


def calculate(names, groups, q):
    widths = np.array([len(groups[name]) for name in names])
    d = int(widths.sum())
    if sorted(k for name in names for k in groups[name]) != list(range(d)):
        raise ValueError("Group map must partition the encoded input")
    encoded = np.empty(d)
    for name, mass, width in zip(names,q,widths,strict=True):
        encoded[groups[name]] = mass/width
    encoded = np.maximum(encoded,.05)
    encoded = (encoded/encoded.mean()).astype(np.float32)
    realized = np.array([encoded[groups[name]].astype(float).sum() for name in names])
    share = realized/realized.sum()
    intended = q/q.sum()
    inflation = share/intended
    return dict(importance_mass_correlation=float(np.corrcoef(q,realized)[0,1]),
                width_mass_correlation=float(np.corrcoef(widths,realized)[0,1]),
                max_share_inflation=float(inflation.max()),
                groups={n: dict(width=int(widths[i]),floored_group_importance=float(q[i]),
                                actual_mass=float(realized[i]),actual_share=float(share[i]),
                                intended_share=float(intended[i]),inflation=float(inflation[i]))
                        for i,n in enumerate(names)})


def audit(supplement):
    maps=json.loads((supplement/"tables/group_map.json").read_text())
    result={}
    for ds,expected in ORIGINAL.items():
        groups=maps[ds]["encoded_feature_groups"]
        units={}
        for seed in range(20260827,20260832):
            src=supplement/"historical/results/netflow_v2_fiw_pilot"/ds/f"seed_{seed}"/"metrics.json"
            old=json.loads(src.read_text())
            weights=old["semantic_feature_weights"]
            names=[name for name in groups if groups[name]]
            if set(weights)!=set(names):
                raise ValueError("Archived group names disagree")
            units[seed]=calculate(names,groups,np.array([weights[name] for name in names]))
        keys=["importance_mass_correlation","width_mass_correlation","max_share_inflation"]
        medians={k:float(np.median([u[k] for u in units.values()])) for k in keys}
        display=[round(medians[k],n) for k,n in zip(keys,[4,4,2],strict=True)]
        if display!=list(expected):
            raise ValueError(f"Independent recomputation {ds}: {display} vs {expected}")
        result[ds]=dict(medians=medians,verified_against_dated_audit=True,units=units)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--supplement",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    a.out.write_text(json.dumps(audit(a.supplement),indent=2,allow_nan=False)+"\n")
