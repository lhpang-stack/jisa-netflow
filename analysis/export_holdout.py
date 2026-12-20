"""Export the targeted early-stopping sensitivity and check its eligibility and denominators."""
import argparse
import csv
import json
from pathlib import Path
from shutil import copyfile
from fiwae.provenance import sha256


def export(results, counts, out):
    with counts.open() as f:
        targeted={(r["domain"],int(r["seed"])) for r in csv.DictReader(f) if r["representation"]=="hard"
                  and int(r["holdout_rows_with_training_match"])*2>=int(r["holdout_rows"])}
    located={(p.parent.parent.name,int(p.parent.name.split("_")[1])) for p in results.glob("*/*/evaluation.json")}
    if targeted!=located:
        raise ValueError(f"Eligibility and evaluation differ: {targeted ^ located}")
    rows=[]
    for ds,seed in sorted(targeted):
        rel=Path(ds)/f"seed_{seed}"
        src=results/rel
        decision=src/"fit-decisions.json"
        audit=json.loads((src/"evaluation.json").read_text())
        if sha256(decision)!=audit["fit_binding"]:
            raise ValueError(str(decision))
        target=out/rel
        target.mkdir(exist_ok=True,parents=True)
        copyfile(decision,target/decision.name)
        copyfile(src/"evaluation.json",target/"evaluation.json")
        fitted=json.loads(decision.read_text())
        for model,method in audit["methods"].items():
            obj=fitted[model]
            if sha256(src/f"{model}.pt")!=obj["new_checkpoint_sha256"] or obj["n_optimized"]!=42500:
                raise ValueError("Targeted fit differs from receipt")
            for subset,scores in method.items():
                for cutoff in ("fixed_fpr_1pct","fixed_fpr_5pct"):
                    previous=scores[cutoff]["original"]
                    new=scores[cutoff]["revised"]
                    rows.append(dict(domain=ds,seed=seed,method=model,cohort=subset,cutoff=cutoff,
                        n_holdout=obj["n_holdout_novel"],n_normal=scores["n_normal"],n_attack=scores["n_attack"],
                        recall=new["recall"],original_recall=previous["recall"],delta_recall=new["recall"]-previous["recall"],
                        fpr=new["false_positive_rate"],original_fpr=previous["false_positive_rate"],
                        delta_fpr=new["false_positive_rate"]-previous["false_positive_rate"]))
    if len(rows)!=len(targeted)*12:raise ValueError("Missing model evaluations")
    with (out/"sensitivity.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");w.writeheader();w.writerows(rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ["results","counts","out"]:p.add_argument(name,type=Path)
    a=p.parse_args();export(a.results,a.counts,a.out)
