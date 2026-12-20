"""Verify decisions, sample membership and frozen-result arithmetic, then export reviewed cell tables."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from fiwae.provenance import sha256
from overlap_audit import ROLES
from purified_eval import DEV, FIT, TEST, GRID, cohort, hash_mask, load, masks, signature


def table(path, rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader();w.writerows(rows)


def identified(mask,ids):
    ids=np.asarray(ids,dtype='<i8')
    if len(np.unique(ids))!=len(ids) or len(mask)!=len(ids):
        raise ValueError('Invalid source row identifiers or mask length')
    return {'all_rows':len(mask),'retained_rows':int(mask.sum()),'boolean_mask_sha256':hash_mask(mask),
            'selected_source_ordinals_i64le_sha256':hashlib.sha256(ids[mask].tobytes()).hexdigest()}


def verify_cell(ds,seed,arrays,fit,out,cache):
    decpath=out/'development-selection.json'; dec=load(decpath)
    result=load(out/'purified-results.json')
    if result['decision_sha256']!=sha256(decpath) or dec['fit_binding_sha256']!=sha256(fit/'binding.json'):
        raise ValueError('Changed decision or fit binding')
    if seed!=dec['seed'] or set(dec['selection'])!=set(GRID):
        raise ValueError('Wrong cell identity or methods')
    available=list(DEV)+list(result['evaluations'])
    expected=set(ROLES)|({'confirmation'} if (arrays/'X_confirmation.npy').exists() else set())
    if set(available)!=expected:
        raise ValueError('Role list incomplete')
    data={r:np.load(arrays/f'X_{r}.npy',mmap_mode='r') for r in available}
    labels={r:np.load(arrays/f'y_{r}.npy') for r in available}
    attacks={r:np.load(arrays/f'attack_{r}.npy') for r in available}
    ids={r:np.load(arrays/f'source_row_index_{r}.npy') for r in available}
    ids_all=np.concatenate(list(ids.values()))
    if len(ids_all)!=len(np.unique(ids_all)):
        raise ValueError('Source row repeat across roles')
    ref={'threshold_calibration':FIT,'validation':DEV[:-1],
         **{r:(DEV+TEST if r=='confirmation' else DEV) for r in result['evaluations']}}
    stages={}
    selected_masks={}
    for c in dec['candidates']:
        step=(c['method'],c['level']); r=load(fit/step[0]/f'candidate_{step[1]:.2f}.json')
        if r['checkpoint_sha256']!=c['checkpoint_sha256'] or r['checkpoint_sha256']!=sha256(fit/step[0]/f'candidate_{step[1]:.2f}.pt'):
            raise ValueError('Candidate checkpoint binding failed')
        sig=signature(r)
        # Data are immutable within this invocation. Reuse masks for identical (domain, projection).
        key=(ds,sig)
        if key not in cache:
            cache[key]=masks(data,sig,ref)
        st=cache[key]
        for r,k in [('threshold_calibration','calibration'),('validation','candidate_dev')]:
            if cohort(st[r],labels[r],attacks[r])!=c[k]:
                raise ValueError((ds,seed,step,'candidate mask mismatch',r))
        stages[step]=st
        if step[1]==dec['selection'][step[0]]:
            selected_masks[step[0]]=st
    membership=[]
    for method,levels in GRID.items():
        candidates=[c for c in dec['candidates'] if c['method']==method]
        if sorted(c['level'] for c in candidates)!=sorted(levels):
            raise ValueError('Malformed candidate grid')
        winner=max(candidates,key=lambda c:(c['decision_dev_recall'],c['decision_dev_ap'],-c['level']))
        if winner['level']!=dec['selection'][method]:
            raise ValueError('Incorrect development winner')
    for role in ['validation',*result['evaluations']]:
        sets=stages.values() if role=='validation' else selected_masks.values()
        common=np.logical_and.reduce([s[role] for s in sets])
        original=dec['common_validation'] if role=='validation' else result['evaluations'][role]['common_coverage']
        if cohort(common,labels[role],attacks[role])!=original:
            raise ValueError((ds,seed,'common membership mismatch',role))
        membership.append(dict(dataset=ds,seed=seed,role=role,cohort='common',**identified(common,ids[role])))
    for (method,level),stage in stages.items():
        role='threshold_calibration'
        membership.append(dict(dataset=ds,seed=seed,role=role,cohort=f'{method}_{level:g}',**identified(stage[role],ids[role])))
    facts=[]; family=[]; search=[]
    for c in dec['candidates']:
        search.append(dict(dataset=ds,seed=seed,method=c['method'],level=c['level'],selected=c['level']==dec['selection'][c['method']],
            width=c['projected_width'],calibration_normal=c['calibration']['normal'],
            candidate_validation_normal=c['candidate_dev']['normal'],candidate_validation_attack=c['candidate_dev']['attack'],
            shared_validation_normal=dec['common_validation']['normal'],shared_validation_attack=dec['common_validation']['attack'],
            common_validation_recall=c['decision_dev_recall'],common_validation_ap=c['decision_dev_ap'],
            threshold_01=c['thresholds']['0.01'],threshold_05=c['thresholds']['0.05']))
    for role,record in result['evaluations'].items():
        if record['references']!=ref[role]:
            raise ValueError('Wrong exclusion stages')
        for method,item in record['methods'].items():
            for estimand in ['own','common']:
                population=item['own_coverage'] if estimand=='own' else record['common_coverage']
                for alpha,values in item[estimand].items():
                    n0,n1=population['normal'],population['attack']
                    if ((n0 and values['fp']/n0!=values['fpr']) or (n1 and values['tp']/n1!=values['recall'])
                        or values['n']!=n0+n1 or sum(x['detected'] for x in values['family'].values())!=values['tp']):
                        raise ValueError('Inconsistent confusion or family totals')
                    family_tpr=[]
                    for name,count in population['families'].items():
                        if name=='Benign':
                            continue
                        f=values['family'].get(name)
                        if f is None and count['retained'] or f is not None and f['count']!=count['retained']:
                            raise ValueError('Inconsistent family membership')
                        if f is not None:
                            family_tpr.append(f['recall'])
                        family.append(dict(dataset=ds,seed=seed,role=role,method=method,cohort=estimand,alpha=alpha,
                              family=name,all_family_rows=count['all'],retained=count['retained'],
                              detected=f['detected'] if f is not None else 0,recall=f['recall'] if f else None))
                    facts.append(dict(dataset=ds,seed=seed,role=role,method=method,cohort=estimand,alpha=alpha,
                         normal=n0,attack=n1,total_normal=population['all_normal'],total_attack=population['all_attack'],
                         tp=values['tp'],fp=values['fp'],recall=values['recall'],fpr=values['fpr'],
                         family_count_with_rows=len(family_tpr),total_families=sum(n!='Benign' for n in population['families']),
                         macro_recall_present_families=float(np.mean(family_tpr)) if family_tpr else None,
                         pauc_standardized_01=values['standardized_pauc_1pct']))
    return membership,search,facts,family


def main(args):
    rows=[[],[],[],[]]
    seen=0
    for domain in sorted(args.arrays.iterdir()):
        ds=domain.name;cache={}
        for receipt in sorted((args.results/ds).glob('seed_*/purified-results.json')):
            unit=receipt.parent;seed=int(unit.name.removeprefix('seed_'))
            parts=verify_cell(ds,seed,domain/'arrays',args.runs/ds/unit.name,unit,cache)
            for bucket,new in zip(rows,parts,strict=True):bucket.extend(new)
            seen+=1
    if seen==0 or args.require_cells is not None and seen!=args.require_cells:
        raise ValueError(f'Expected cells mismatch: found {seen}')
    args.output.mkdir(exist_ok=False,parents=True)
    for n,r in zip(['cohort-membership','clean-candidate-selection','clean-performance','clean-families'],rows,strict=True):
        table(args.output/(n+'.csv'),r)
    (args.output/'verification.json').write_text(json.dumps({'cells':seen,'verified':['fit binding and checkpoint file hashes',
       'candidate-specific calibration and validation masks','common validation and test membership with source ordinal hashes',
       'winner recall/AP/grid ordering','confusion totals and per-family counts'],
       'table_row_counts':[len(r) for r in rows]},indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ['arrays','runs','results','output']:p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--require-cells',type=int)
    main(p.parse_args())
