"""Describe within-training-role equal vectors across the early-stopping row split."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split


def run(args):
    rows=[]
    for source in sorted(args.base.glob('partitions/*/*/overlap/*_codes.npz')):
        rep=source.name.removesuffix('_codes.npz')
        if rep not in ['raw_signature','full'] and not rep.endswith('_hard'):
            continue
        outer,domain=source.parents[2].name,source.parents[1].name
        with np.load(source,allow_pickle=False) as stream:
            values=stream['ae_train']
        seeds=range(20260827,20260832) if rep in ['raw_signature','full'] else [int(rep.split('_')[1])]
        for seed in seeds:
            tr,va=train_test_split(np.arange(len(values)),test_size=.15,random_state=seed,shuffle=True)
            keys=np.intersect1d(np.unique(values[tr]),np.unique(values[va]),assume_unique=True)
            rows.append(dict(domain=domain,outer_seed=outer,inner_seed=seed,representation=rep,
                 training_rows=len(tr),holdout_rows=len(va),shared_unique_keys=len(keys),
                 affected_training_rows=int(np.isin(values[tr],keys).sum()),
                 affected_holdout_rows=int(np.isin(values[va],keys).sum()),
                 affected_training_fraction=float(np.isin(values[tr],keys).mean()),
                 affected_holdout_fraction=float(np.isin(values[va],keys).mean())))
    frame=pd.DataFrame(rows)
    frame.to_csv(args.out,index=False,lineterminator='\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    run(p.parse_args())
