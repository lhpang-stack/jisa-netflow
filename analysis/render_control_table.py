"""Render the primary balanced-track contrasts with the same set of columns for every domain."""
import argparse
import json
from pathlib import Path


def render(summary):
    names={"nf_bot_iot_v2":"BoT","nf_cse_cic_ids2018_v2":"CSE","nf_ton_iot_v2":"ToN","nf_unsw_nb15_v2":"UNSW"}
    effects=["RF minus ordinary","RF minus uniform groups","RF minus mean permuted assignment",
             "Hard RF minus mean random support","RF jointly weighted minus RF score-only"]
    contrasts={(r["dataset"],r["contrast"]):r for r in summary if r["metric"]=="recall_1" and r["track"]=="test_balanced"}
    lines=[r"\begin{table}[tbp]",r"\centering",
           r"\caption{Post-review comparisons on the four original balanced test partitions. Entries are mean within-seed differences in attack recall, in percentage points, at each model's frozen nominal-1\% threshold. Uniform gives each group equal mass; Shuffled permutes the observed group weights. The random-support column compares independently development-selected pipelines. The supplement gives achieved FPRs, fixed-budget comparisons, and all five seed differences.}",
           r"\label{tab:matched-controls}",r"\small",r"\setlength{\tabcolsep}{4pt}",
           r"\begin{tabular}{@{}lrrrrr@{}}",r"\toprule",
           r"& \multicolumn{3}{c}{GC-FIW minus} & Hard RF minus & GC-FIW minus \\",
           r"\cmidrule(lr){2-4}",r"Domain & Ordinary & Uniform & Shuffled & Random support & Score-only \\",r"\midrule"]
    for domain,short in names.items():
        rows=[contrasts[domain,k] for k in effects]
        if any(r["n_paired_seeds"]!=5 for r in rows):
            raise ValueError("Require all five paired seeds")
        lines.append(short+" & "+" & ".join(f"{100*r['mean']:+.2f}" for r in rows)+r" \\")
    lines += [r"\bottomrule",r"\end{tabular}",r"\end{table}"]
    return "\n".join(lines)+"\n"


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("contrasts",type=Path);p.add_argument("out",type=Path)
    args=p.parse_args()
    args.out.write_text(render(json.loads(args.contrasts.read_text())))
