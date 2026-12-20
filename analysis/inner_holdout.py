"""Audit the normal early-stopping holdout for the original full and historical selected hard inputs."""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.model_selection import train_test_split

sys.path.insert(0, str(Path(__file__).parent / "identity"))
from overlap_audit import encoded_blocks, exact_codes


def audit(data, maps):
    rows = []
    for ds in sorted(maps):
        x = np.load(data/ds/"arrays/X_ae_train.npy", mmap_mode="r")
        if len(x) != 50000:
            raise ValueError(ds)
        metadata = json.loads((data/ds/"input-overlap/summary.json").read_text())["representations"]
        full = exact_codes({"fit": encoded_blocks(x, None)})["fit"]
        for seed in range(20260827,20260832):
            train,hold = train_test_split(np.arange(len(x)), test_size=.15, shuffle=True, random_state=seed)
            idx = metadata[f"hard_seed_{seed}"]["columns"]
            for name,vector in [("full",full),("hard",exact_codes({"fit":encoded_blocks(x,idx)})["fit"])]:
                shared = np.intersect1d(vector[train],vector[hold])
                rows.append(dict(domain=ds, seed=seed, representation=name, training_rows=len(train),
                                 holdout_rows=len(hold), shared_distinct_inputs=len(shared),
                                 training_rows_with_holdout_match=int(np.isin(vector[train],shared).sum()),
                                 holdout_rows_with_training_match=int(np.isin(vector[hold],shared).sum())))
    return rows


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",required=True,type=Path);p.add_argument("--group-map",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    rows=audit(a.data, json.loads(a.group_map.read_text()))
    with a.out.open("w",newline="") as out:
        w=csv.DictWriter(out, fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader();w.writerows(rows)
