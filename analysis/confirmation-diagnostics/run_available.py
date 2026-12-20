"""Process newly completed diagnostics from an active local reconstruction. One finite pass."""
import argparse
from pathlib import Path
from types import SimpleNamespace

import replay_diagnostics as historical
import score_diagnostics as additional
from aggregate import aggregate

def main(a):
    for mode,fits,output in [("replay",a.replay,a.out/"historical-replay-diagnostics"),
                             ("new",a.runs,a.out/"diagnostic-runs")]:
        for unit in sorted(fits.glob("*/seed_*")):
            domain=unit.parent.name;seed=int(unit.name.removeprefix("seed_"));base=a.data/domain
            if mode=="replay":
                ready=all((unit/v/"fit-receipt.json").is_file() for v in historical.METHODS.values())
            else:
                ready=all((unit/name/f"candidate_{g:.2f}.json").is_file() for name,grid in additional.GRIDS.items() for g in grid)
            if not ready: continue
            newroles=[]
            dest=output/domain/unit.name
            freq=(base/"source-frequency/archive-counts.json").is_file()
            for role in ["threshold_calibration","test_balanced","test_natural","confirmation"]:
                if role.startswith("test") or role=="confirmation":
                    if not (base/"input-overlap/summary.json").is_file(): continue
                if role=="confirmation" and not (base/"arrays/X_confirmation.npy").is_file(): continue
                if role=="confirmation" and not (base/"input-overlap/full_float32_confirmation_unseen.npy").is_file(): continue
                prev=dest/(role+".json")
                packed=(mode=="replay" and role=="confirmation" and (unit.parent/"score-receipt.json").exists())
                if prev.exists():
                    observed=additional.read(prev)
                    if (observed["normal_frequency_available"]==freq and
                        (not packed or "score_archive_byte_identical" in observed)):
                        continue
                newroles.append(role)
            if mode=="replay":
                args=SimpleNamespace(data=base,replay=a.replay,out=output,history=a.history)
                for role in newroles:
                    historical.evaluate(args,seed,role)
            elif newroles:
                additional.main(SimpleNamespace(data=base,unit=unit,out=dest,config=a.config,roles=newroles))
            if mode=="new" and (unit/"selected.json").exists() and not (dest/"full_selection_check.json").exists():
                additional.seal(unit,dest)
            if newroles: print(mode,domain,seed,newroles,flush=True)
        for d in sorted(output.glob("*")):
            for r in ["test_balanced","test_natural","confirmation"]:
                completed=sorted(int(p.parent.name.removeprefix("seed_")) for p in d.glob(f"seed_*/{r}.json"))
                if not completed: continue
                f=d/(r+"-summary.json")
                additional.dump(f,aggregate(d,r,completed))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ["data","replay","runs","out","history","config"]: p.add_argument("--"+name,required=True,type=Path)
    main(p.parse_args())
