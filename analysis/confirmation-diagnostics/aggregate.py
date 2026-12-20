"""Summarize complete paired seeds for a single domain and role without pooling rows across fits."""
import argparse
import json
from pathlib import Path
from statistics import mean
from math import isclose

METHODS=("ordinary","rf","hard")

def spread(values):
    if any(x is None for x in values): return None
    return {"mean":mean(values),"min":min(values),"max":max(values),"seeds":values}

def aggregate(folder,role,seeds):
    records=[json.loads((folder/f"seed_{s}"/f"{role}.json").read_text()) for s in seeds]
    if [r["seed"] for r in records]!=seeds or len(set(seeds))!=len(seeds):
        raise ValueError("Invalid seed set")
    if len({r["source_row_id_sha256"] for r in records})!=1 or any(r["role"]!=role or r["domain"]!=folder.name for r in records):
        raise ValueError("Unpaired sample identity")
    output={"domain":folder.name,"role":role,"seeds":seeds,"provenance":records[0]["provenance"],
            "all_historical_summaries_verified":None,"methods":{},"paired_differences":{}}
    if all("all_checked_historical_summaries_exact" in m for r in records for m in r["models"].values()):
        output["all_historical_summaries_verified"]=all(m["all_checked_historical_summaries_exact"] for r in records for m in r["models"].values())
    for m in METHODS:
        out={}
        for label,key in [("all","all"),("own_novel",("hard" if m=="hard" else "full")+"_input_novel"),("common_novel","common_novel")]:
            v=[r["models"][m]["by_cohort"][key] for r in records]
            frequencies={}
            for p in ["1pct","5pct"]:
                frequencies[p]={n:spread([x["fixed"][p][n] for x in v]) for n in ["fpr","recall"]}
            family_names=list(v[0]["families"])
            family_stats={}
            for f in family_names:
                family_stats[f]={"retained":spread([x["families"][f]["retained"] for x in v]),
                    "eligible":spread([x["families"][f]["eligible"] for x in v]),
                    "recall_1pct":spread([x["families"][f]["recall_1pct"] for x in v])}
            def value_at_one(x):
                return next((p["recall"] for p in x.get("common_fpr_diagnostic",[]) if p["budget"]==.01),None)
            out[label]={"thresholds":frequencies,"retained_normal":spread([x["normal_retained"] for x in v]),
                        "retained_attack":spread([x["attack_retained"] for x in v]),
                        "eligible_normal":v[0]["normal_eligible"],"eligible_attack":v[0]["attack_eligible"],
                        "macro_1pct_represented":spread([x["macro_1pct_over_represented_families"] for x in v]),
                        "actual_at_most_1pct_recall":spread([value_at_one(x) for x in v]),
                        "standardized_pauc_0_01":spread([x.get("standardized_pauc_0_01") for x in v]),
                        "families":family_stats}
        output["methods"][m]=out
    for cohort in ["all","common_novel"]:
        paired={}
        for l,r in [("rf","ordinary"),("hard","ordinary"),("hard","rf")]:
            x=output["methods"][l][cohort];y=output["methods"][r][cohort]
            if x["retained_normal"]!=y["retained_normal"] or x["retained_attack"]!=y["retained_attack"]:
                raise ValueError("Different method denominators in paired effect")
            def diff(a,b):
                if a is None or b is None: return None
                return spread([va-vb for va,vb in zip(a["seeds"],b["seeds"],strict=True)])
            paired[l+"_minus_"+r]={"nominal_one_recall":diff(x["thresholds"]["1pct"]["recall"],y["thresholds"]["1pct"]["recall"]),
               "family_macro_one_recall":diff(x["macro_1pct_represented"],y["macro_1pct_represented"]),
               "actual_at_most_one_recall":diff(x["actual_at_most_1pct_recall"],y["actual_at_most_1pct_recall"]),
               "pauc":diff(x["standardized_pauc_0_01"],y["standardized_pauc_0_01"])}
        output["paired_differences"][cohort]=paired
    return output

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain",required=True,type=Path)
    p.add_argument("--role",required=True,choices=["confirmation","test_balanced","test_natural"])
    p.add_argument("--seeds",type=int,nargs="+",required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(aggregate(a.domain,a.role,a.seeds),indent=2,allow_nan=False)+"\n")
