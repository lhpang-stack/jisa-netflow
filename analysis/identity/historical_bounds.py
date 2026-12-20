"""Worst-case bounds on original threshold rates in a novel-input subset using archived confusion counts."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

METHODS={'ordinary_ae':'netflow_v2_pilot','gc_fiw':'netflow_v2_group_conserving_fiw',
         'hard_selection_ae':'netflow_v2_feature_selection'}


def rate_bounds(positives, all_n, retained_n):
    if not 0<=retained_n<=all_n or not 0<=positives<=all_n:
        raise ValueError((positives,all_n,retained_n))
    if not retained_n:
        return None,None
    return max(0,positives-(all_n-retained_n))/retained_n,min(positives,retained_n)/retained_n


def main(base, hist, output):
    rows=[]
    unit_differences=[]
    con=json.loads((hist/'netflow_v2_confirmation_0063'/'confirmation_metrics.json').read_text())
    for dom in sorted(base.iterdir()):
        if not (dom/'input-overlap'/'summary.json').exists():
            continue
        ds=dom.name
        cm={ (m['method'],m['seed']):m['metrics']['threshold_metrics'] for d in con['datasets']
             if d['dataset_id']==ds for m in d['models']}
        for seed in range(20260827,20260832):
            E={k:json.loads((hist/v/ds/f'seed_{seed}'/'metrics.json').read_text())['evaluation']
               for k,v in METHODS.items()}
            for role in ['test_balanced','test_natural']+(['confirmation'] if cm else []):
                y=np.load(dom/'arrays'/f'y_{role}.npy')
                masks=dom/'input-overlap'
                full=np.load(masks/f'full_float32_{role}_unseen.npy')
                hard=np.load(masks/f'hard_seed_{seed}_{role}_unseen.npy')
                if np.any(hard&~full):
                    raise ValueError('Hard novelty should imply full-input novelty')
                for cohort,mask,compared in [('full_unseen',full,['ordinary_ae','gc_fiw']),
                                             ('common_full_hard_unseen',hard,list(METHODS))]:
                    for track in ['fixed_fpr_1pct','fixed_fpr_5pct']:
                        for label,name,numerator in [(1,'recall','true_positive'),(0,'fpr','false_positive')]:
                            n=int((y==label).sum()); keep=int(((y==label)&mask).sum()); r={}
                            for method in compared:
                                record=cm[method,seed][track] if role=='confirmation' else E[method][role][track]
                                if sum(record['confusion_matrix'][label])!=n:
                                    raise ValueError('Frozen class denominator mismatch')
                                k=record[numerator]
                                lo,hi=rate_bounds(k,n,keep); r[method]=(lo,hi)
                                rows.append({'dataset':ds,'role':role,'seed':seed,'cohort':cohort,'track':track,
                                             'rate':name,'class_n':n,'retained_n':keep,'method':method,
                                             'original_positives':k,'lower':lo,'upper':hi})
                            for method in compared[1:]:
                                lo,hi=r[method]; blo,bhi=r['ordinary_ae']
                                unit_differences.append({'dataset':ds,'role':role,'seed':seed,'cohort':cohort,'track':track,
                                             'rate':name,'retained_n':keep,'method_minus_ordinary':method,
                                             'lower':None if keep==0 else lo-bhi,'upper':None if keep==0 else hi-blo})
    if not rows:
        raise ValueError('No completed input audit found')
    output.mkdir(parents=True,exist_ok=False)
    for filename,data in [('historical-novelty-rate-bounds.csv',rows),('historical-novelty-difference-bounds.csv',unit_differences)]:
        with (output/filename).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ['data','history-results','output']:
        p.add_argument('--'+k,type=Path,required=True)
    args=p.parse_args();main(args.data,args.history_results,args.output)
