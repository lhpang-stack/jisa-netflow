"""Resolve newly shared observations by raw identifier removal, categorical encoding and numeric precision."""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from fiwae.netflow_preprocess import engineer_features, load_preprocessing_config
from fiwae.provenance import sha256
from overlap_audit import ROLES, describe, exact_codes, raw_blocks


def compact_blocks(raw, original, preprocessor, keep, meta, mode):
    cats=[ids for col in meta['categorical_columns'] if (ids:=meta['encoded_feature_groups'][col])]
    numeric=[col for col in meta['numeric_columns'] if meta['encoded_feature_groups'][col]]
    numids=[meta['encoded_feature_groups'][col][0] for col in numeric]
    for start in range(0,len(raw),2048):
        chunk=raw.iloc[start:start+2048]
        x=preprocessor.transform(chunk)[:,keep]
        if not np.isfinite(x).all() or not np.array_equal(x.astype(np.float32),original[start:start+len(chunk)]):
            raise ValueError('Chunked reconstruction differs from stored float32 model input')
        words=np.empty((len(chunk),len(numeric)+len(cats)),dtype='<u8')
        if mode=='encoded_categories_raw_numerics':
            words[:,:len(numeric)]=next(raw_blocks(chunk,numeric))
        else:
            nums=x[:,numids].copy()
            nums[nums==0]=0.
            words[:,:len(numeric)] = nums.astype('<f8',copy=False).view('<u8')
        # Each surviving one-hot group can be represented losslessly by 0 or its active index plus one.
        for j,ids in enumerate(cats):
            g=x[:,ids]
            active=g.sum(axis=1)
            if not np.isin(g,[0.,1.]).all() or not np.isin(active,[0.,1.]).all():
                raise ValueError('Non one-hot group')
            words[:,len(numeric)+j]=np.where(active==0.,0,np.argmax(g,axis=1)+1)
        yield words


def run(base,output):
    ds=base.name; a=base/'arrays'
    gp=base/f'{ds}_grouped_roles.csv.gz'
    receipt=json.loads((base/'arrays-receipt.json').read_text())
    if sha256(gp)!=receipt['group_identity']['expected_sha256']:
        raise ValueError('Grouped file differs from historical file')
    meta=json.loads((a/'metadata.json').read_text())
    cfg=load_preprocessing_config(a/'resolved_preprocessing.toml')
    f=pd.read_csv(gp,dtype={'pattern_signature':str})
    by_role={r:f.loc[f.role==r] for r in ROLES}
    cp=base/f'{ds}_confirmation.csv.gz'
    if cp.exists():
        ch=json.loads((base/'confirmation-recovery.json').read_text())['csv_identity']
        if sha256(cp)!=ch['expected_sha256']:
            raise ValueError('Confirmation file differs from historical file')
        by_role['confirmation']=pd.read_csv(cp,dtype={'pattern_signature':str}).drop(columns='RawAttack')
    allrows=pd.concat(by_role.values(),ignore_index=True)
    grouping=json.loads((base/f'{ds}_grouping.json').read_text())
    cols=[c for c in grouping['signature_columns'] if c!='DNS_QUERY_ID']
    if len(cols)!=40:
        raise ValueError('Expected 40 original split fields after dropping DNS_QUERY_ID')
    model_input=engineer_features(allrows,cfg)
    labels={r:g.Label.to_numpy(np.int64) for r,g in by_role.items()}
    original={r:np.load(a/f'X_{r}.npy',mmap_mode='r') for r in by_role}
    start=0;raw={};split={}
    for r,g in by_role.items():
        split[r]=allrows.iloc[start:start+len(g)]
        raw[r]=model_input.iloc[start:start+len(g)];start+=len(g)
    if sha256(a/'preprocessor.joblib')!=receipt['arrays_sha256']['preprocessor.joblib']:
        raise ValueError('Changed preprocessor')
    pre=joblib.load(a/'preprocessor.joblib');keep=np.load(a/'encoded_keep_mask.npy')
    results={'raw_40_without_dns_id':describe(exact_codes({r:raw_blocks(g,cols) for r,g in split.items()}),labels)}
    for mode in ['encoded_categories_raw_numerics','encoded_float64']:
        results[mode]=describe(exact_codes({r:compact_blocks(g,original[r],pre,keep,meta,mode)
                                          for r,g in raw.items()}),labels)
    f32=json.loads((base/'input-overlap'/'summary.json').read_text())['representations']
    order=[results['raw_40_without_dns_id'],f32['engineered_before_constant_removal'],f32['engineered_nonempty_groups'],
           results['encoded_categories_raw_numerics'],results['encoded_float64'],f32['full_float32']]
    for before,after in zip(order,order[1:]):
        for l,r in zip(before['pairs'],after['pairs'],strict=True):
            for side in ['right_affected','left_affected']:
                if l[side]['all']['shared_rows']>r[side]['all']['shared_rows']:
                    raise ValueError('A coarser representation split formerly equal rows')
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps({'dataset':ds,'representations':results,'checked_float32_rows':sum(map(len,labels.values()))},indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--domain-dir',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.domain_dir,a.output)
