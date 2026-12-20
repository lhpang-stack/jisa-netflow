"""Build the manuscript overlap table from the pairwise input-identity audit."""
import argparse
import json
from pathlib import Path

DOMAINS = {
    "nf_bot_iot_v2":"BoT", "nf_cse_cic_ids2018_v2":"CSE",
    "nf_ton_iot_v2":"ToN", "nf_unsw_nb15_v2":"UNSW",
}


def row(dataset, domain, role):
    reps = dataset["representations"]
    def counts(name):
        return reps[name]["evaluation_overlap_against_role_union"][role]["evaluation_rows"]
    if counts("historical_41_field_signature")["all"]["shared_rows"]:
        raise ValueError("Unexpected overlap in historical source signatures")
    full = counts("full_float32")
    both = sum(full[c]["shared_rows"] for c in ["normal","attack"])
    if both != full["all"]["shared_rows"]:
        raise ValueError("Inconsistent label totals")
    h = [counts(f"hard_seed_{s}")["all"]["shared_rows"] for s in range(20260827, 20260832)]
    label = "Balanced test" if role=="test_balanced" else "Confirmation"
    return f"{domain} & {label} & {full['all']['rows']:,} & {full['normal']['shared_rows']:,} & {full['attack']['shared_rows']:,} & {min(h):,}--{max(h):,} " + r"\\"

def render(data):
    loaded = {name:json.loads((data/name/"summary.json").read_text()) for name in DOMAINS}
    lines = [row(loaded[k], d, "test_balanced") for k,d in DOMAINS.items()]
    lines += [r"\addlinespace", row(loaded["nf_cse_cic_ids2018_v2"],"CSE","confirmation"),
             row(loaded["nf_ton_iot_v2"],"ToN","confirmation")]
    return r"""\begin{table}[tbp]
\centering
\caption{Evaluation records whose detector input also occurs in earlier roles. For the balanced test the reference contains the four development roles. For the historical confirmation it contains all six exploratory roles. No evaluation record shared a 41-field source signature with its reference. The hard column gives the range of affected records across five selected supports.}
\label{tab:input-overlap}
\small
\begin{tabular}{@{}llrrrr@{}}
\toprule
& & & \multicolumn{2}{c}{Full input} & Hard input \\
\cmidrule(lr){4-5}
Domain & Evaluation & Records & Normal & Attack & All records \\
\midrule
""" + "\n".join(lines) + r"""
\bottomrule
\end{tabular}
\end{table}
"""

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    args.output.write_text(render(args.data))
