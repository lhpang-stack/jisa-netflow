"""Compare complete alternate partitions with their contemporaneous single-thread reference."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean


def render(primary, selected):
    methods=["ordinary","rf","hard"]
    names={"nf_cse_cic_ids2018_v2":"CSE","nf_ton_iot_v2":"ToN"}
    lines=[r"\begin{table}[tbp]",r"\centering",
           r"\caption{Sensitivity to outer partition on the balanced exploratory track. Every entry is a mean of five fits using one CPU thread. Each cell gives attack recall and realized FPR (\%) at the nominal-1\% threshold. Alternative partitions reassign whole source patterns from the same exploratory record pool and refit all three methods.}",
           r"\label{tab:partitions}",r"\small",r"\begin{tabular}{@{}llrrr@{}}",r"\toprule",
           r"Domain & Partition & Ordinary AE & GC-FIW & Hard selection \\",r"\midrule"]
    for ds,short in names.items():
        for outer in ["original",20261125,20261126]:
            cells=[]
            for method in methods:
                if outer=="original":
                    rows=[r for r in selected if (r["dataset"],r["arm"],r["track"])==(ds,method,"test_balanced")]
                    if len({r["seed"] for r in rows})!=5 or len(rows)!=5: raise ValueError("Missing comparator")
                    recall=mean(float(r["recall_1"]) for r in rows);fpr=mean(float(r["fpr_1"]) for r in rows)
                else:
                    row=next(r for r in primary["primary"] if r["domain"]==ds and r["outer"]==outer)
                    recall=row["recall"][method];fpr=row["fpr"][method]
                cells.append(f"{recall:.4f} / {100*fpr:.2f}")
            lines.append(" & ".join([short if outer=="original" else "",str(outer),*cells])+r" \\")
    return "\n".join(lines+[r"\bottomrule",r"\end{tabular}",r"\end{table}"])+"\n"


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ["partitions","selected","out"]:p.add_argument(k,type=Path)
    a=p.parse_args()
    with a.selected.open() as f: rows=list(csv.DictReader(f))
    a.out.write_text(render(json.loads(a.partitions.read_text()),rows))
