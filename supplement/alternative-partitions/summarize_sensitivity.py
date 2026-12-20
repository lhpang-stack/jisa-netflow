"""Aggregate only complete paired model fits; keep each outer partition separate."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from fiwae.provenance import sha256

DOMAINS = ['nf_cse_cic_ids2018_v2','nf_ton_iot_v2']
SPLITS = [20261125,20261126]
INNER = range(20260827,20260832)
METHODS = ['ordinary','rf','hard']
TRACKS = ['test_balanced','test_natural']


def load(path):
    return json.loads(path.read_text())


def scores_for(seed_dir,method,role,value):
    basename = f'{role}_{value:.2f}'
    path = seed_dir / method / f'{basename}.npy'
    record = load(seed_dir / method / f'{basename}.json')
    if not record['selected'] or sha256(path) != record['scores_sha256']:
        raise ValueError('Scores do not match the selected model')
    return np.load(path), record


def metrics(labels, scores, threshold, mask):
    y, s = labels[mask], scores[mask]
    tp = int(np.sum((y==1) & (s>=threshold)))
    fp = int(np.sum((y==0) & (s>=threshold)))
    n1, n0 = int(np.sum(y==1)), int(np.sum(y==0))
    return dict(n=len(y), n_attack=n1,n_normal=n0,tp=tp,fp=fp,
                recall=tp/n1 if n1 else None,fpr=fp/n0 if n0 else None,
                pauc_1pct=float(roc_auc_score(y,s,max_fpr=.01)) if n1 and n0 else None)


def paired_frame(data):
    units = ['domain','outer_seed','inner_seed','track','cohort','threshold_label']
    rows = []
    for key, part in data[data.cohort.isin(['all','common_unexposed'])].groupby(units):
        m = part.set_index('method')
        if set(m.index)!=set(METHODS) or m.n.nunique()!=1 or m.n_normal.nunique()!=1:
            raise ValueError('Paired comparisons require a common population')
        for test,ref in [('rf','ordinary'),('hard','ordinary'),('rf','hard')]:
            out = dict(zip(units,key,strict=True),test=test,reference=ref)
            for metric in ['recall','fpr','pauc_1pct']:
                out['delta_'+metric]=m.loc[test,metric] - m.loc[ref,metric]
            rows.append(out)
    return pd.DataFrame(rows)


def run(args):
    args.out.mkdir(parents=True,exist_ok=True)
    rows, families, role_pairs, transitions = [], [], [], []
    for domain in DOMAINS:
        mappings = {}
        for outer in SPLITS:
            part = args.base/'partitions'/str(outer)/domain
            info = load(part/'partition.json')
            grouped = pd.read_csv(part/f'{domain}_grouped_roles.csv.gz',
                                  usecols=['source_row_index','role','pattern_signature','Label'],
                                  dtype={'pattern_signature':str})
            mappings[outer] = grouped.set_index('source_row_index',verify_integrity=True)
            if len(grouped) != info['assigned_rows']:
                raise ValueError('Wrong grouped population')
            labels = {r:np.load(part/'arrays'/f'y_{r}.npy') for r in TRACKS}
            attacks = {r:np.load(part/'arrays'/f'attack_{r}.npy') for r in TRACKS}
            for method_path in sorted((part/'overlap').glob('*.json')):
                rep = method_path.stem
                for rec in load(method_path)['pairs']:
                    left,right=rec['left_affected'],rec['right_affected']
                    for group in ['all','normal','attack']:
                        role_pairs.append(dict(domain=domain,outer_seed=outer,representation=rep,
                            left=rec['left'],right=rec['right'],group=group,shared_keys=rec['shared_distinct_vectors'],
                            left_rows=left[group]['rows'],left_rows_affected=left[group]['shared_rows'],
                            right_rows=right[group]['rows'],right_rows_affected=right[group]['shared_rows']))
            for inner in INNER:
                seed_dir=args.base/'results'/str(outer)/domain/f'seed_{inner}'
                if not (seed_dir/'complete.json').exists():
                    if args.partial: continue
                    raise ValueError(f'Unfinished unit {seed_dir}')
                if not (part/'overlap'/f'seed_{inner}_hard.json').exists():
                    if args.partial: continue
                    raise ValueError(f'Missing overlap evidence {seed_dir}')
                selection=load(seed_dir/'selected.json')
                if set(selection)!=set(METHODS) or load(seed_dir/'complete.json')['selected']!=selection:
                    raise ValueError('Unexpected method selection')
                for role in TRACKS:
                    full=np.load(part/'overlap'/f'full_{role}_unseen.npy')
                    hard=np.load(part/'overlap'/f'seed_{inner}_hard_{role}_unseen.npy')
                    if np.any(hard & ~full):
                        raise ValueError('Hard projection cannot create new distinctions for identical full inputs')
                    for method in METHODS:
                        value=selection[method]
                        scores,record=scores_for(seed_dir,method,role,value)
                        thresholds=load(seed_dir/method/f'candidate_{value:.2f}.json')['thresholds']
                        y=labels[role]; fam=attacks[role]
                        unseen = hard if method=='hard' else full
                        for cname,mask in [('all',np.ones(len(y),bool)),('method_unexposed',unseen),
                                           ('method_exposed',~unseen),('common_unexposed',hard & full)]:
                            for cutoff,t in thresholds.items():
                                out=metrics(y,scores,t,mask)
                                base={'domain':domain,'outer_seed':outer,'inner_seed':inner,'track':role,
                                      'method':method,'selected_value':value,'cohort':cname,'threshold_label':cutoff}
                                rows.append(dict(base,threshold=t,**out))
                                if cutoff!='1pct': continue
                                if cname=='all':
                                    frozen=record['at_threshold'][cutoff]
                                    if abs(out['recall']-frozen['recall'])>1e-12 or abs(out['pauc_1pct']-record['pauc_standardized_1pct'])>1e-12:
                                        raise ValueError('Inconsistent saved metrics')
                                for category in np.unique(fam[y==1]):
                                    m=mask & (y==1) & (fam==category)
                                    count=int(m.sum()); hits=int((scores[m]>=t).sum())
                                    families.append(dict(base,family=category,rows=count,detections=hits,
                                                         recall=hits/count if count else None))
        a,b=(mappings[o] for o in SPLITS)
        paired=a.join(b,how='inner',lsuffix='_a',rsuffix='_b')
        if not np.array_equal(paired.pattern_signature_a,paired.pattern_signature_b):
            raise ValueError('Original pattern identity mismatch between alternate splits')
        for roles,subset in paired.groupby(['role_a','role_b','Label_a']):
            transitions.append(dict(domain=domain,split_a=SPLITS[0],split_b=SPLITS[1],
                    role_a=roles[0],role_b=roles[1],label=roles[2],rows=len(subset),
                    unique_41field_patterns=subset.pattern_signature_a.nunique()))
    data=pd.DataFrame(rows)
    if data.empty: raise ValueError('No complete training/overlap unit')
    comparisons=paired_frame(data)
    grouping=['domain','outer_seed','track','cohort','threshold_label','test','reference']
    paired=comparisons.groupby(grouping,as_index=False).agg(n_pairs=('inner_seed','nunique'),
                recall_gain_mean=('delta_recall','mean'),recall_gain_min=('delta_recall','min'),
                recall_gain_max=('delta_recall','max'),positive_recall_gains=('delta_recall',lambda v: int((v>0).sum())),
                fpr_gain_mean=('delta_fpr','mean'),pauc_gain_mean=('delta_pauc_1pct','mean'))
    for name,table in [('units',data),('families',pd.DataFrame(families)),('paired_units',comparisons),
                       ('paired_summary',paired),('role_overlap',pd.DataFrame(role_pairs)),
                       ('between_partition_overlap',pd.DataFrame(transitions))]:
        table.to_csv(args.out/f'{name}.csv',index=False,lineterminator='\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--partial',action='store_true',help='For internal progress only')
    run(p.parse_args())
