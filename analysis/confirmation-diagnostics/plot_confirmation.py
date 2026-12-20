"""Summarize paired transfer diagnostics from declared seeds. No fitting or threshold selection."""
import argparse
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ARMS={"ordinary":"Ordinary AE","rf":"GC-FIW","hard":"Hard selection"}
SOURCE="source_occurrences_of_observed_signatures"
UNIQUE="equal_observed_signatures"
RECORD="role_records"

def records(folder,seed):
    out={}
    for r in ["threshold_calibration","test_natural","confirmation"]:
        row=json.loads((folder/f"seed_{seed}"/(r+".json")).read_text())
        if row["seed"]!=seed or row["role"]!=r:
            raise ValueError("Role or seed mismatch")
        if not row["normal_frequency_available"]:
            raise ValueError("Frequency sensitivity needs archive multiplicities for every role")
        out[r]=row
    if len({r["model_selection_sha256"] for r in out.values()})!=1:
        raise ValueError("Cannot compare populations from different selected model sets")
    return out

def differences(seeds):
    shifts=[]
    for seed,roles in seeds.items():
        for method in ARMS:
            old=roles["test_natural"]["models"][method]["normal_tail"]
            new=roles["confirmation"]["models"][method]["normal_tail"]
            for q in [.95,.99]:
                earlier=next(p["survival"] for p in old["tail"] if p["calibration_quantile"]==q)
                later=next(p["survival"] for p in new["tail"] if p["calibration_quantile"]==q)
                # Two observation axes: pattern cohort (old versus new) and frequency weighting.
                matched=dict(old_equal=earlier[UNIQUE],new_equal=later[UNIQUE],
                             old_source=earlier[SOURCE],new_source=later[SOURCE],
                             old_sample_records=earlier[RECORD],new_sample_records=later[RECORD])
                shifts.append(dict(seed=seed,method=method,quantile=q,filtered_populations=matched,
                    old_unique_minus_role_records=earlier[UNIQUE]-earlier[RECORD],
                    new_unique_minus_old_unique=later[UNIQUE]-earlier[UNIQUE],
                    new_source_minus_old_source=later[SOURCE]-earlier[SOURCE],
                    old_source_minus_equal=earlier[SOURCE]-earlier[UNIQUE],
                    new_source_minus_equal=later[SOURCE]-later[UNIQUE],
                    old_unique_count=old["unique_observed_signatures"],new_unique_count=new["unique_observed_signatures"]))
    return shifts

def main(a):
    seeds={s:records(a.domain,s) for s in a.seeds}
    plt.rcParams.update({"font.size":8,"axes.spines.top":False,"axes.spines.right":False,
                         "pdf.fonttype":42,"axes.titlesize":10,"axes.titleweight":"normal"})
    fig,axes=plt.subplots(2,3,figsize=(8.1,5.2),layout="constrained",sharex="row",sharey="row")
    palette={"calibration":"#313b43","test_natural":"#587890","confirmation":"#be6234","weighted":"#27734d"}
    axes[0,0].set_ylabel("Normal observations at or above cutoff (%)")
    axes[1,0].set_ylabel("Attack recall (%)")
    for col,(name,label) in enumerate(ARMS.items()):
        x=None
        for role,key,display,mk in [("threshold_calibration","calibration","Calibration records","o"),
                ("test_natural","test_natural","Exploratory natural records","s"),
                ("confirmation","confirmation","Confirmation patterns","^"),
                ("confirmation","weighted","Source-weighted confirmation","D")]:
            traces=[]
            for roles in seeds.values():
                pts=roles[role]["models"][name]["normal_tail"]["tail"]
                pts=[p for p in pts if .9<=p["calibration_quantile"]<=.995]
                x=np.array([(1-p["calibration_quantile"])*100 for p in pts])
                weight = SOURCE if key=="weighted" else RECORD
                traces.append([p["survival"][weight]*100 for p in pts])
            axes[0,col].plot(x,np.mean(traces,axis=0),color=palette[key],marker=mk,ms=3,lw=1,linestyle="--" if key=="weighted" else "-",label=display)
        axes[0,col].set_title(label)
        axes[0,col].set_xscale("log")
        axes[0,col].set_xticks([.5,1,2.5,5,10],[.5,1,2.5,5,10])
        axes[0,col].set_xlabel("Nominal calibration tail (%)")
        for cohort,display,color,mk in [("all","All confirmation patterns","#315a74","o"),
                                        ("common_novel","Common unseen inputs","#bf6235","^")]:
            traces=[]
            for roles in seeds.values():
                row=roles["confirmation"]["models"][name]["by_cohort"][cohort]
                pts=row.get("common_fpr_diagnostic",[])
                if not pts:
                    raise ValueError("A requested subgroup lacks both classes")
                pts=[p for p in pts if p["budget"]<=.01]
                x=[p["budget"]*100 for p in pts]
                traces.append([p["recall"]*100 for p in pts])
            axes[1,col].plot(x,np.mean(traces,axis=0),color=color,marker=mk,ms=3,lw=1,label=display)
        axes[1,col].set_xlabel("Diagnostic FPR budget (%)")
        axes[1,col].set_xticks([.1,.25,.5,.75,1.0])
        for row in range(2):
            axes[row,col].grid(axis="y",alpha=.2)
    for row in range(2):
        y_peak=max(max(line.get_ydata()) for ax in axes[row,:] for line in ax.get_lines())
        axes[row,0].set_ylim(0,max(1,y_peak*1.10))
    axes[0,0].legend(loc="upper left",fontsize=6,frameon=False)
    axes[1,0].legend(loc="upper left",fontsize=6,frameon=False)
    modes={r["provenance"] for roles in seeds.values() for r in roles.values()}
    if len(modes)!=1: raise ValueError("Different score provenance across plotted units")
    kind="post-review refits" if next(iter(modes))=="post-review retrained models" else "historical fit reconstruction"
    if all(roles["confirmation"].get("score_archive_byte_identical") for roles in seeds.values()):
        kind="verified confirmation scores"
    fig.suptitle(f"{a.label}   |   {kind}, {len(seeds)} paired seed"+("s" if len(seeds)!=1 else ""),fontsize=11)
    a.out.mkdir(parents=True,exist_ok=True)
    for ext in ["pdf","png"]: fig.savefig(a.out/f"normal_tail_and_roc.{ext}",dpi=260)
    plt.close(fig)
    result={"domain":a.domain.name,"explicit_seeds":list(seeds),"paired_weighting_and_cohort_shifts":differences(seeds)}
    (a.out/"weighting_sensitivity.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain",required=True,type=Path,help="diagnostic output directory for one domain")
    p.add_argument("--label",required=True)
    p.add_argument("--seeds",type=int,nargs="+",required=True)
    p.add_argument("--out",type=Path,required=True)
    main(p.parse_args())
