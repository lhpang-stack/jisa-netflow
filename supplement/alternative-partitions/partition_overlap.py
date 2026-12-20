"""Audit exact six-role overlap on the alternate exploratory partitions and fitted supports."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from fiwae.netflow_preprocess import engineer_features, load_preprocessing_config
from fiwae.provenance import sha256
from overlap_audit import ROLES, describe


class Interner:
    """Store one canonical row on disk for every digest; compare bytes on each reuse."""
    def __init__(self, storage):
        self.storage = storage
        self.end = 0
        self.lookup = {}

    def encode(self, row):
        value = row.tobytes()
        digest = hashlib.blake2b(value, digest_size=16).digest()
        previous = self.lookup.get(digest)
        if previous is None:
            index = len(self.lookup)
            self.storage.seek(self.end)
            self.storage.write(value)
            self.lookup[digest] = self.end, index
            self.end += len(value)
            return index
        offset, index = previous
        self.storage.seek(offset)
        if self.storage.read(len(value)) != value:
            raise RuntimeError('Unequal vectors have the same digest; exact audit aborted')
        return index


def canonical_block(block):
    x = np.ascontiguousarray(block)
    if not np.isfinite(x).all():
        raise ValueError('Nonfinite representation')
    if np.signbit(x[x == 0]).any():
        x = x.copy()
        x[x == 0] = 0
    return x


def encode_blocks(blocks):
    parts = {role: [] for role in ROLES}
    with tempfile.TemporaryFile() as spill:
        interner = Interner(spill)
        for role, matrix in blocks:
            block = canonical_block(matrix)
            ids = np.fromiter((interner.encode(row) for row in block), count=len(block), dtype=np.int32)
            parts[role].append(ids)
    return {r: np.concatenate(v) for r, v in parts.items()}


def raw_blocks(csv, cfg, selected_names):
    for batch in pd.read_csv(csv, chunksize=4096):
        engineered = engineer_features(batch, cfg)
        if selected_names is not None:
            engineered = engineered[selected_names]
        # Here each integral observation has an exact IEEE binary64 representation.
        # Fixing a common dtype across chunks prevents an integer/float inference
        # difference from splitting an otherwise identical row.
        for col in engineered.select_dtypes(include='integer'):
            if np.any(np.abs(engineered[col].to_numpy(dtype=object)) > 2**53):
                raise ValueError(f'Large integer requires a different encoding: {col}')
        for role, data in engineered.groupby(batch.role, sort=False):
            yield role, data.to_numpy(dtype='<f8')


def array_blocks(arrays, indices):
    for role in ROLES:
        features = np.load(arrays/f'X_{role}.npy', mmap_mode='r')
        if features.dtype != np.float32:
            raise ValueError('Unexpected model dtype')
        for start in range(0,len(features),2048):
            rows = features[start:start+2048]
            yield role, rows if indices is None else rows[:,indices]


def report_one(root, name, codes, y, binding):
    base = root/'overlap'
    base.mkdir(exist_ok=True)
    report = describe(codes,y,base,name)
    for r in ROLES:
        if len(codes[r]) != len(y[r]):
            raise ValueError('Role alignment failed')
    report['binding'] = binding
    np.savez_compressed(base/f'{name}_codes.npz', **codes)
    (base/f'{name}.json').write_text(json.dumps(report,indent=2)+'\n')


def run(args):
    root = args.partition
    part = json.loads((root/'partition.json').read_text())
    arrays = root/'arrays'
    csv = root/f'{part["domain"]}_grouped_roles.csv.gz'
    metadata = json.loads((arrays/'metadata.json').read_text())
    if sha256(csv) != part['partition_sha256'] or metadata['source_sha256'] != part['partition_sha256']:
        raise ValueError('Partition changed')
    y = {r:np.load(arrays/f'y_{r}.npy') for r in ROLES}
    cfg = load_preprocessing_config(arrays/'resolved_preprocessing.toml')
    binding = {'partition_sha256':part['partition_sha256'], 'model_schema':sha256(arrays/'metadata.json')}
    if args.representation == 'raw':
        frame = pd.read_csv(csv, usecols=['role','Label','source_row_index','pattern_signature'],
                            dtype={'pattern_signature':str})
        codes = {}
        for r in ROLES:
            view = frame.loc[frame.role==r]
            if not (np.array_equal(view.Label,y[r]) and
                    np.array_equal(view.source_row_index,np.load(arrays/f'source_row_index_{r}.npy'))):
                raise ValueError('Source/array row identity mismatch')
            codes[r] = view.pattern_signature.to_numpy(dtype='U16')
        report_one(root,'raw_signature',codes,y,binding)
        for name,cols in [('engineered_raw',None),('retained_raw',
                [k for k,v in metadata['encoded_feature_groups'].items() if v])]:
            name_binding = dict(binding, columns=cols)
            report_one(root,name,encode_blocks(raw_blocks(csv,cfg,cols)),y,name_binding)
    elif args.representation == 'full':
        report_one(root,'full',encode_blocks(array_blocks(arrays,None)),y,binding)
    else:
        selected = json.loads((args.result/'selected.json').read_text())['hard']
        candidate = args.result/'hard'/f'candidate_{selected:.2f}.json'
        record = json.loads(candidate.read_text())
        indices = record['indices']
        if not indices or len(indices) != len(set(indices)):
            raise ValueError('Invalid selected hard projection')
        report_one(root,args.result.name+'_hard',encode_blocks(array_blocks(arrays,indices)),y,
                   dict(binding,selected=selected,indices=indices,record_sha256=sha256(candidate)))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--partition',type=Path,required=True)
    p.add_argument('--representation',choices=['raw','full','hard'],required=True)
    p.add_argument('--result',type=Path,help='seed_* result directory for the hard representation')
    run(p.parse_args())
