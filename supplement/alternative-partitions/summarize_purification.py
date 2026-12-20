"""Summarize common novel-cohort/threshold reselection for the four outer partitions."""
import argparse
import json
from pathlib import Path

import pandas as pd

from fiwae.provenance import sha256
from summarize_sensitivity import DOMAINS, SPLITS, INNER, METHODS, TRACKS, paired_frame


def load(p):
    return json.loads(p.read_text())


def run(args):
    args.out.mkdir(exist_ok=True,parents=True)
    rows, families, clean_dev = [], [], []
    for domain in DOMAINS:
        for outer in SPLITS:
            for seed in INNER:
                tag=Path(str(outer))/domain/f'seed_{seed}'
                rp=args.base/'purified'/tag
                if not (rp/'purified-results.json').exists():
                    if args.partial: continue
                    raise ValueError(f'Missing {rp}')
                decision=load(rp/'development-selection.json')
                data=load(rp/'purified-results.json')
                if data['decision_sha256'] != sha256(rp/'development-selection.json'):
                    raise ValueError('Selection and evaluation differ')
                if set(data['evaluations'])!=set(TRACKS):
                    raise ValueError('Expected only two exploratory evaluation tracks')
                old=load(args.base/'results'/tag/'selected.json')
                unit=dict(domain=domain,outer_seed=outer,inner_seed=seed)
                for record in decision['candidates']:
                    cleaner=record['calibration']; valid=decision['common_validation']
                    clean_dev.append(dict(unit,method=record['method'],level=record['level'],
                              clean_calibration_n=cleaner['rows'],calibration_n=cleaner['all_rows'],
                              common_validation_n=valid['rows'],validation_n=valid['all_rows'],
                              development_recall=record['decision_dev_recall'],development_ap=record['decision_dev_ap'],
                              selected_after=record['level']==decision['selection'][record['method']]))
                for role,track in data['evaluations'].items():
                    for method in METHODS:
                        met=track['methods'][method]
                        for cohort,coverage,result in [('common_unexposed',track['common_coverage'],met['common']),
                                                       ('method_unexposed',met['own_coverage'],met['own'])]:
                            for alpha,summary in result.items():
                                key='1pct' if alpha=='0.01' else '5pct' if alpha=='0.05' else None
                                if not key or summary['n']!=coverage['rows']:
                                    raise ValueError('Incorrect threshold or denominator')
                                row=dict(unit,track=role,method=method,cohort=cohort,threshold_label=key,
                                         selected_before=old[method],selected_after=decision['selection'][method],
                                         all_n=coverage['all_rows'],n=coverage['rows'],n_normal=coverage['normal'],
                                         n_attack=coverage['attack'],tp=summary['tp'],fp=summary['fp'],
                                         recall=summary['recall'],fpr=summary['fpr'],pauc_1pct=summary['standardized_pauc_1pct'])
                                if coverage['normal'] and abs(row['fp']/coverage['normal']-row['fpr'])>1e-12:
                                    raise ValueError('Inconsistent FPR')
                                if coverage['attack'] and abs(row['tp']/coverage['attack']-row['recall'])>1e-12:
                                    raise ValueError('Inconsistent recall')
                                rows.append(row)
                                if key=='1pct':
                                    for category,stats in summary['family'].items():
                                        families.append(dict(unit,track=role,method=method,cohort=cohort,
                                                             family=category,**stats))
    d=pd.DataFrame(rows)
    if d.empty: raise ValueError('Missing purified runs')
    comparisons=paired_frame(d)
    group=['domain','outer_seed','track','cohort','threshold_label','test','reference']
    pairs=comparisons.groupby(group,as_index=False).agg(n_pairs=('inner_seed','nunique'),
         recall_gain_mean=('delta_recall','mean'),recall_gain_min=('delta_recall','min'),
         recall_gain_max=('delta_recall','max'),fpr_gain_mean=('delta_fpr','mean'),
         pauc_gain_mean=('delta_pauc_1pct','mean'),positive_recall_gains=('delta_recall',lambda v: int((v>0).sum())))
    for name,table in [('purified_units',d),('purified_families',pd.DataFrame(families)),
                       ('purified_development',pd.DataFrame(clean_dev)),('purified_paired_units',comparisons),
                       ('purified_paired_summary',pairs)]:
        table.to_csv(args.out/f'{name}.csv',index=False,lineterminator='\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',required=True,type=Path); p.add_argument('--out',required=True,type=Path)
    p.add_argument('--partial',action='store_true',help='For progress checks only')
    run(p.parse_args())
