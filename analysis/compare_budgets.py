"""Summarize controlled hard-support effects at fixed K and selected-arm effects on common novel rows."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from summarize_controls import DOMAINS, SEEDS, stats


def hard_budgets(path):
    with path.open() as f:
        rows=list(csv.DictReader(f))
    result=[]
    for ds in DOMAINS:
        for value in [.25,.50,.75]:
            inside=[r for r in rows if r["dataset"]==ds and float(r["fraction"])==value]
            seed_rows=[]
            for s in SEEDS:
                group=[r for r in inside if int(r["seed"])==s]
                target=next(r for r in group if r["arm"]=="hard")
                controls=[r for r in group if r["arm"].startswith("random_support_")]
                if len(controls)!=5 or {r["groups"] for r in group}!={target["groups"]}:
                    raise ValueError("Unequal group budgets or incomplete controls")
                detail={"seed":s,"k":int(target["groups"])}
                for field in ["recall_1","fpr_1","recall_5","fpr_5","standardized_pauc_1","width","parameters"]:
                    other=[float(r[field]) for r in controls]
                    detail[field]=dict(rf=float(target[field]),random=other,
                                       delta=float(target[field])-float(np.mean(other)))
                seed_rows.append(detail)
            result.append(dict(domain=ds,level=value,seed_rows=seed_rows,
                               recall_1=stats([s["recall_1"]["delta"] for s in seed_rows]),
                               fpr_1=stats([s["fpr_1"]["delta"] for s in seed_rows])))
    return result


def novel(root):
    units=[]
    for ds in DOMAINS:
        for seed in SEEDS:
            data=json.loads((root/ds/f"seed_{seed}.json").read_text())
            for row in data["rows"]:
                perf=row["performances"]
                if row["comparison"]=="shared_full_input":
                    comparisons=[
                        ("RF minus uniform","rf",["uniform"]),
                        ("RF minus permuted","rf",[f"permuted_{i}" for i in range(1,6)]),
                        ("RF minus score-only","rf",["score_only"])]
                else:
                    ref=next(k for k in perf if k.startswith("random_support_"))
                    comparisons=[(f"RF minus {ref}", "hard", [ref])]
                for name,target,refs in comparisons:
                    entry=dict(domain=ds,seed=seed,role=row["role"],comparison=name,
                               n_attack=row["population"]["attack"],n_normal=row["population"]["normal"])
                    for metric in ["recall","fpr","standardized_pauc_1pct"]:
                        x=perf[target]["1pct"][metric]
                        y=[perf[r]["1pct"][metric] for r in refs]
                        entry[metric+"_difference"]=None if x is None or None in y else x-float(np.mean(y))
                    units.append(entry)
    return units


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("supplement",type=Path)
    a=p.parse_args()
    s=a.supplement
    values=dict(fixed_K=hard_budgets(s/"matched-controls/matched-k.csv"),
                shared_novelty=novel(s/"control-novelty"))
    (s/"matched-controls/additional-contrasts.json").write_text(json.dumps(values,indent=2,allow_nan=False)+"\n")
