"""Post-review evaluation with candidate-specific exposure exclusion and common comparison populations."""
import argparse
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import average_precision_score, roc_auc_score

from fiwae.metrics import binary_metrics, recall_by_attack_category
from fiwae.model import Autoencoder
from fiwae.netflow_baseline import _training_view, fixed_fpr_threshold, load_pilot_config
from fiwae.provenance import sha256
from fiwae.train_baseline import reconstruction_errors
from overlap_audit import encoded_blocks, exact_codes

GRID={'ordinary':[0.0],'rf':[.25,.5,1.0],'hard':[.25,.5,.75]}
FIT=['ae_train','feature_weight']
DEV=FIT+['threshold_calibration','validation']
TEST=['test_balanced','test_natural']


def load(path):
    return json.loads(path.read_text())


def write(path,value):
    tmp=path.with_suffix('.partial')
    tmp.write_text(json.dumps(value,allow_nan=False,indent=2,sort_keys=True)+'\n')
    tmp.replace(path)


def new_vectors(ids,role,refs):
    return ~np.isin(ids[role],np.unique(np.concatenate([ids[r] for r in refs])))


def hash_mask(mask):
    return hashlib.sha256(mask.astype(np.bool_).tobytes()).hexdigest()


def cohort(mask,y,attack):
    return {'rows':int(mask.sum()),'all_rows':len(mask),'normal':int((mask&(y==0)).sum()),
            'attack':int((mask&(y==1)).sum()),'all_normal':int((y==0).sum()),'all_attack':int((y==1).sum()),
            'families':{str(f):{'all':int((attack==f).sum()),'retained':int((mask&(attack==f)).sum())}
                        for f in np.unique(attack)},'mask_sha256':hash_mask(mask)}


def signature(record):
    return None if record['indices'] is None else tuple(record['indices'])


def masks(x,cols,role_refs):
    ids=exact_codes({r:encoded_blocks(v,None if cols is None else list(cols)) for r,v in x.items()})
    return {role:new_vectors(ids,role,refs) for role,refs in role_refs.items()}


def score(modelpath,record,x,view):
    if sha256(modelpath)!=record['checkpoint_sha256']:
        raise ValueError(f'Checkpoint changed: {modelpath}')
    model=Autoencoder(record['width'],tuple(record['hidden']))
    model.load_state_dict(torch.load(modelpath,map_location='cpu',weights_only=True))
    projected=x if record['indices'] is None else x[:,record['indices']]
    weights=None if record['weights'] is None else np.asarray(record['weights'],np.float32)
    values,_=reconstruction_errors(model,projected,view,weights)
    if not np.isfinite(values).all():
        raise ValueError('Nonfinite scores')
    return values


def summarize(y,s,att,t):
    has_both=np.unique(y).size==2
    y_att=(y==1); y_norm=(y==0)
    detect=s>=t
    return {'n':len(y),'recall':float(detect[y_att].mean()) if y_att.any() else None,
            'fpr':float(detect[y_norm].mean()) if y_norm.any() else None,
            'tp':int(detect[y_att].sum()),'fp':int(detect[y_norm].sum()),
            'standardized_pauc_1pct':float(roc_auc_score(y,s,max_fpr=.01)) if has_both else None,
            'family':recall_by_attack_category(y,att,s,t)}


def run(arrays,rundir,out,config):
    binding=load(rundir/'binding.json')
    if binding['soft_config']!=sha256(config):
        raise ValueError('Wrong configuration')
    for name,expected in binding['fit_inputs'].items():
        if sha256(arrays/(name+'.npy'))!=expected:
            raise ValueError(f'Wrong source array: {name}')
    if sha256(arrays/'metadata.json')!=binding['metadata']:
        raise ValueError('Wrong metadata')
    view=_training_view(replace(load_pilot_config(config),seed=int(binding['seed'])))
    if view.training.device != 'cpu':
        raise ValueError('CPU rebinding would change numerical settings')
    records={}
    for method,levels in GRID.items():
        for level in levels:
            f=rundir/method/f'candidate_{level:.2f}.json'
            r=load(f)
            if (r['method'],r['value'])!=(method,level) or (method=='hard')!=(r['indices'] is not None):
                raise ValueError('Candidate mismatch')
            records[(method,level)] = (r,f.with_suffix('.pt'))
    out.mkdir(parents=True,exist_ok=True)
    def role(kind,r):
        return np.load(arrays/f'{kind}_{r}.npy',mmap_mode='r')
    x={r:role('X',r) for r in DEV}; y={r:role('y',r) for r in DEV}
    att={r:role('attack',r) for r in DEV}
    if y['ae_train'].any() or y['threshold_calibration'].any():
        raise ValueError('Training/calibration normal-only contract failed')
    reps={signature(rec) for rec,_ in records.values()}
    exclusion={rep:masks(x,rep,{'threshold_calibration':FIT,'validation':DEV[:-1]}) for rep in reps}
    common_dev=np.logical_and.reduce([m['validation'] for m in exclusion.values()])
    if np.unique(y['validation'][common_dev]).size!=2:
        raise ValueError('No common two-class candidate comparison set')
    selected={}; thresholds={}; candidates=[]
    for method,levels in GRID.items():
        scores=[]
        for level in levels:
            rec,ckpt=records[(method,level)]
            cm=exclusion[signature(rec)]['threshold_calibration']
            if not cm.any():
                raise ValueError('No novel normal calibration rows')
            # Score full roles in archive order, then mask. Batch-size changes could move exact ties.
            cal=score(ckpt,rec,x['threshold_calibration'],view)[cm]
            t={str(a):fixed_fpr_threshold(cal,a) for a in (.01,.05)}
            thresholds[(method,level)]=t
            s=score(ckpt,rec,x['validation'],view)[common_dev]
            v=binary_metrics(y['validation'][common_dev],s,t['0.01'])
            scores.append((v['recall'],v['average_precision'],-level))
            candidates.append({'method':method,'level':level,'checkpoint_sha256':rec['checkpoint_sha256'],
                               'projected_width':rec['width'],'calibration':cohort(cm,y['threshold_calibration'],att['threshold_calibration']),
                               'candidate_dev':cohort(exclusion[signature(rec)]['validation'],y['validation'],att['validation']),
                               'decision_dev_recall':v['recall'],'decision_dev_ap':v['average_precision'],
                               'thresholds':t})
        selected[method]=-max(scores)[2]
    decision={'protocol':'post-review-purified-evaluation-v1','fit_binding_sha256':sha256(rundir/'binding.json'),
              'script_sha256':sha256(Path(__file__)),'overlap_implementation_sha256':sha256(Path(__file__).with_name('overlap_audit.py')),
              'seed':binding['seed'],'candidates':candidates,'common_validation':cohort(common_dev,y['validation'],att['validation']),
              'selection':selected,'scoring_threads':torch.get_num_threads()}
    # Publish this deterministic decision before loading any evaluation-role data.
    dec=out/'development-selection.json'
    if dec.exists() and load(dec)!=decision:
        raise ValueError('Run is bound to a different development-only selection')
    write(dec,decision)
    evaluation=TEST+(['confirmation'] if (arrays/'X_confirmation.npy').exists() else [])
    for r in evaluation:
        x[r]=role('X',r);y[r]=role('y',r);att[r]=role('attack',r)
    role_refs={r:(DEV+TEST if r=='confirmation' else DEV) for r in evaluation}
    chosen={m:records[(m,l)] for m,l in selected.items()}
    test_masks={rep:masks(x,rep,role_refs) for rep in {signature(c) for c,_ in chosen.values()}}
    output={}
    for role_name in evaluation:
        mc=np.logical_and.reduce([v[role_name] for v in test_masks.values()])
        yc=y[role_name]; ac=att[role_name]
        methods={}
        for m,(rec,path) in chosen.items():
            t=thresholds[(m,selected[m])]
            s=score(path,rec,x[role_name],view)
            own=test_masks[signature(rec)][role_name]
            methods[m]={'own_coverage':cohort(own,yc,ac),'own':{a:summarize(yc[own],s[own],ac[own],v) for a,v in t.items()},
                        'common':{a:summarize(yc[mc],s[mc],ac[mc],v) for a,v in t.items()}}
        output[role_name]={'references':role_refs[role_name],'common_coverage':cohort(mc,yc,ac),'methods':methods,
                           'input_sha256':{n:sha256(arrays/f'{n}_{role_name}.npy') for n in ['X','y','attack','source_row_index']}}
    write(out/'purified-results.json',{'decision_sha256':sha256(dec),'evaluations':output})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ['arrays','run','output','config']:
        p.add_argument('--'+arg,type=Path,required=True)
    p.add_argument('--threads',type=int,default=1)
    args=p.parse_args();torch.set_num_threads(args.threads)
    run(args.arrays,args.run,args.output,args.config)
