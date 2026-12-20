"""Check model/role-level reconciliation before exporting exploratory sensitivity summaries."""
import argparse
import json
from pathlib import Path
from shutil import copyfile


def check(base,out):
    roles=["threshold_calibration","test_balanced","test_natural"]
    domains=["nf_bot_iot_v2","nf_cse_cic_ids2018_v2","nf_ton_iot_v2","nf_unsw_nb15_v2"]
    records=[]
    for ds in domains:
        selected=roles+([] if ds in [domains[0],domains[3]] else ["confirmation"])
        for seed in range(20260827,20260832):
            for role in selected:
                p=base/"diagnostics"/ds/f"seed_{seed}"/f"{role}.json"
                unit=json.loads(p.read_text())
                if (unit["domain"],unit["seed"],unit["role"])!=(ds,seed,role):
                    raise ValueError(str(p))
                for method,model in unit["models"].items():
                    if not model["all_checked_historical_summaries_exact"] or not all(model["historical_cutoff_recovery"].values()):
                        raise ValueError(f"Historical metric mismatch {ds} {seed} {role} {method}")
                    if role=="confirmation" and not unit["score_archive_byte_identical"]:
                        raise ValueError(f"Different score file {ds}")
                    records.append(dict(domain=ds,role=role,seed=seed,method=method,
                                        verified_thresholds=model["thresholds"],checks_agree=True))
        for role in ["test_balanced","test_natural"]:
            dest=out/ds
            dest.mkdir(exist_ok=True,parents=True)
            copyfile(base/"tables"/ds/f"{role}-summary.json",dest/f"{role}-summary.json")
    if len(records)!=210:
        raise ValueError(f"Missing role checks: {len(records)}")
    (out/"role-reconciliation.json").write_text(json.dumps(records,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    check(a.work,a.out)
