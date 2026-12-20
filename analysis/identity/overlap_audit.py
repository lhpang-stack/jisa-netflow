"""Exact audit of row identities by role and input representation, without model fitting or scores."""
import argparse
import itertools
import json
from pathlib import Path
import numpy as np
import pandas as pd

from fiwae.netflow_preprocess import engineer_features, load_preprocessing_config
from fiwae.provenance import sha256

ROLES = ['ae_train','threshold_calibration','feature_weight','validation','test_balanced','test_natural']
DEVELOPMENT = ROLES[:4]


def exact_codes(blocks_by_role):
    # Bytes are complete rows. Python resolves hash collisions by exact bytes comparison.
    codebook = {}
    roles = {}
    for role, blocks in blocks_by_role.items():
        parts = []
        for block in blocks:
            if block.ndim != 2 or not block.shape[1]:
                raise ValueError('Expected a nonempty set of columns')
            width = block.dtype.itemsize * block.shape[1]
            contiguous = np.ascontiguousarray(block)
            if block.dtype.kind == 'f':
                if not np.isfinite(contiguous).all():
                    raise ValueError('Non-finite input')
                if np.signbit(contiguous[contiguous == 0]).any():
                    contiguous = contiguous.copy()
                    contiguous[contiguous == 0] = 0
            rows = contiguous.view(np.dtype((np.void, width))).ravel()
            parts.append(np.fromiter((codebook.setdefault(r.tobytes(), len(codebook)) for r in rows),
                                      dtype=np.int32, count=len(rows)))
        roles[role] = np.concatenate(parts)
    return roles


def fraction(n, d):
    return n / d if d else None


def populations(values):
    _, counts = np.unique(values, return_counts=True)
    return {'rows': len(values), 'unique_vectors': len(counts), 'singleton_vectors':int((counts==1).sum()),
            'repeated_vectors':int((counts>1).sum()), 'rows_in_repeated_vectors':int(counts[counts>1].sum()),
            'mean_multiplicity':fraction(len(values),len(counts)),
            'max_multiplicity':int(counts.max(initial=0)),
            'multiplicity_histogram':{str(k):int(v) for k,v in zip(*np.unique(counts,return_counts=True))}}


def affected(values, y, other):
    flag = np.isin(values, other)
    out = {}
    for name, mask in [('all',np.ones(len(y),bool)),('normal',y==0),('attack',y==1)]:
        n = int(mask.sum()); matches = int((flag&mask).sum())
        out[name] = {'rows':n,'shared_rows':matches, 'shared_row_fraction':fraction(matches,n),
                     'distinct_shared_vectors':len(np.unique(values[flag&mask]))}
    return out


def describe(codes, labels, cohort_dir=None, name=''):
    role_info = {}
    for r,v in codes.items():
        role_info[r] = {name:populations(v[mask]) for name,mask in
                       [('all',np.ones(len(v),bool)),('normal',labels[r]==0),('attack',labels[r]==1)]}
    pairs = []
    distinct = {r:np.unique(v) for r,v in codes.items()}
    for left,right in itertools.combinations(codes,2):
        shared = np.intersect1d(distinct[left],distinct[right],assume_unique=True)
        pairs.append({'left':left,'right':right,'shared_distinct_vectors':len(shared),
             'left_affected':affected(codes[left],labels[left],shared),
             'right_affected':affected(codes[right],labels[right],shared)})
    nonoverlap = {}
    for r in ['test_balanced','test_natural','confirmation']:
        if r not in codes:
            continue
        refs = ROLES if r=='confirmation' else DEVELOPMENT
        common = np.unique(np.concatenate([codes[ref] for ref in refs]))
        nonoverlap[r] = {'reference_roles':refs,
                         'evaluation_rows':affected(codes[r],labels[r],common)}
        if cohort_dir:
            np.save(cohort_dir/f'{name}_{r}_unseen.npy',~np.isin(codes[r],common))
    return {'by_role':role_info,'pairs':pairs,'evaluation_overlap_against_role_union':nonoverlap}


def raw_blocks(frame, cols):
    """Column-wise exact integer and numeric-float bit words, stable between role batches."""
    for start in range(0,len(frame),2048):
        b = frame.iloc[start:start+2048]
        words = np.empty((len(b),len(cols)),dtype='<u8')
        for j,c in enumerate(cols):
            a = b[c].to_numpy()
            if a.dtype.kind in 'iu':
                words[:,j] = a.astype('<i8').view('<u8')
            elif a.dtype.kind == 'f' and np.isfinite(a).all():
                a = a.astype('<f8',copy=True)
                a[a==0]=0
                words[:,j] = a.view('<u8')
            else:
                raise ValueError(f'Unexpected dtype for {c}: {a.dtype}')
        yield words


def encoded_blocks(a, cols):
    for i in range(0,len(a),2048):
        b = a[i:i+2048]
        yield b if cols is None else b[:,cols]


def audit(base, dataset, evidence, destination):
    original = json.loads((evidence/f'{dataset}-metadata.json').read_text())
    receipt = json.loads((base/'arrays-receipt.json').read_text())
    if receipt['mismatches'] or receipt['development_hash_mismatches']:
        raise ValueError('Unresolved schema or category-rate disagreement')
    a = base/'arrays'
    grouped_path = base/f'{dataset}_grouped_roles.csv.gz'
    if sha256(grouped_path) != receipt['group_identity']['current_sha256']:
        raise ValueError('Changed grouped role file')
    for f, target in receipt['arrays_sha256'].items():
        if sha256(a/f) != target:
            raise ValueError(f'Changed reconstruction file {f}')
    grouped = pd.read_csv(grouped_path,dtype={'pattern_signature':str})
    cfg = load_preprocessing_config(a/'resolved_preprocessing.toml')
    frames = {r:grouped.loc[grouped.role==r].reset_index(drop=True) for r in ROLES}
    confirmation = base/f'{dataset}_confirmation.csv.gz'
    if confirmation.exists():
        record = json.loads((base/'confirmation-recovery.json').read_text())
        if sha256(confirmation) != record['csv_identity']['current_sha256']:
            raise ValueError('Changed confirmation file')
        frames['confirmation'] = pd.read_csv(confirmation,dtype={'pattern_signature':str},
                                            low_memory=False).drop(columns='RawAttack')
    labels = {r:f.Label.to_numpy(dtype=np.int64) for r,f in frames.items()}
    arrays = {}
    for r,frame in frames.items():
        arrays[r] = np.load(a/f'X_{r}.npy',mmap_mode='r')
        if not (arrays[r].dtype == np.float32 and len(arrays[r])==len(frame)
                and np.array_equal(labels[r], np.load(a/f'y_{r}.npy'))
                and np.array_equal(frame.source_row_index,np.load(a/f'source_row_index_{r}.npy'))):
            raise ValueError(f'Role or identity alignment failed: {r}')
    combined = pd.concat([f[['source_row_index','pattern_signature']] for f in frames.values()])
    if not combined.source_row_index.is_unique:
        raise ValueError('Cross-role source row duplicate')
    result = {'dataset_id':dataset,'sample_order':'grouped CSV source row order within role',
              'grouped_identity':receipt['group_identity'], 'representations':{}}
    if confirmation.exists():
        result['confirmation_selection_sha256']=record['selection_sha256']
    destination.mkdir(exist_ok=False,parents=True)
    def record_stats(name,codes,cols):
        info = describe(codes, labels, destination, name)
        result['representations'][name]={'columns':cols,**info}
    historical={r:np.fromiter((int(s,16) for s in f.pattern_signature),dtype=np.uint64,count=len(f))
                for r,f in frames.items()}
    record_stats('historical_41_field_signature',historical,41)
    if any(p['shared_distinct_vectors'] for p in result['representations']['historical_41_field_signature']['pairs']):
        raise ValueError('Historical raw-signature role separation failed')
    joined = pd.concat(frames.values(),ignore_index=True)
    features = engineer_features(joined,cfg)
    split = {}
    start=0
    for r,f in frames.items():
        split[r] = features.iloc[start:start+len(f)]
        start+=len(f)
    retained = [k for k,ids in original['encoded_feature_groups'].items() if ids]
    for name,cols in [('engineered_before_constant_removal',list(features.columns)),
                      ('engineered_nonempty_groups',retained)]:
        record_stats(name,exact_codes({r:raw_blocks(f,cols) for r,f in split.items()}),cols)
    supports = [x for x in json.loads((evidence/'hard-support.json').read_text()) if x['dataset_id']==dataset]
    if len(supports)!=5 or len(set(x['seed'] for x in supports))!=5:
        raise ValueError('Expected five distinct hard supports')
    for name,cols in [('full_float32',None)]+[(f"hard_seed_{x['seed']}",x['selected_encoded_indices']) for x in supports]:
        record_stats(name,exact_codes({r:encoded_blocks(v,cols) for r,v in arrays.items()}),
                     original['retained_dimension_count'] if cols is None else cols)
    # Projection can collapse inputs but cannot undo an existing equality.
    full = result['representations']['full_float32']
    for name,ref in result['representations'].items():
        if not name.startswith('hard_seed_'):
            continue
        for pair,original_pair in zip(ref['pairs'],full['pairs'],strict=True):
            if (pair['left'],pair['right']) != (original_pair['left'],original_pair['right']):
                raise ValueError('Inconsistent pair order')
            for side in ['left_affected','right_affected']:
                if pair[side]['all']['shared_rows'] < original_pair[side]['all']['shared_rows']:
                    raise ValueError('Projection lost previously shared rows')
    (destination/'summary.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ['domain-dir','evidence','output']:
        parser.add_argument('--'+arg,type=Path,required=True)
    parser.add_argument('--dataset',required=True)
    args=parser.parse_args()
    audit(args.domain_dir,args.dataset,args.evidence,args.output)
