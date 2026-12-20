"""Count full-archive normal occurrences of previously selected normal patterns for FPR diagnostics."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from fiwae.confirmation_generation import _scan_chunks
from fiwae.confirmation_pattern_capacity import _canonical_signature_dtypes
from fiwae.dataset_integrity import row_signatures
from fiwae.provenance import sha256


def pattern_ids(frame):
    return np.fromiter((int(s, 16) for s in frame.pattern_signature), dtype=np.uint64, count=len(frame))


def matching_positions(sorted_ids, observed):
    idx = np.searchsorted(sorted_ids, observed)
    mask = idx < len(sorted_ids)
    in_bounds = np.flatnonzero(mask)
    return idx[in_bounds[sorted_ids[idx[in_bounds]] == observed[in_bounds]]]


def main(base, dataset, out):
    source = json.loads((base/'source-report.json').read_text())
    if sha256(Path(source['archive'])) != source['archive_sha256']:
        raise ValueError('Source archive mismatch')
    grouped = pd.read_csv(base/f'{dataset}_grouped_roles.csv.gz',dtype={'pattern_signature':str},
                          usecols=['role','Label','pattern_signature','source_row_index'])
    con = pd.read_csv(base/f'{dataset}_confirmation.csv.gz',dtype={'pattern_signature':str},
                      usecols=['Label','pattern_signature','source_row_index'])
    old = grouped.loc[grouped.Label==0]
    new = con.loc[con.Label==0]
    old_ids, new_ids = np.unique(pattern_ids(old)), np.unique(pattern_ids(new))
    if len(np.intersect1d(old_ids,new_ids)) or len(new_ids)!=len(new):
        raise ValueError('Expected disjoint raw-pattern populations and a unique confirmation sample')
    ids = np.union1d(old_ids,new_ids)
    n_normal = np.zeros(len(ids),np.int64)
    n_attack = np.zeros(len(ids),np.int64)
    unique_old = np.unique(pattern_ids(grouped))
    numbers = {'source_normal_rows':0,'source_attack_rows':0,
               'normal_rows_matching_any_historical_signature':0}
    grouping = json.loads((base/f'{dataset}_grouping.json').read_text())
    cols = grouping['signature_columns']
    dtypes = _canonical_signature_dtypes(source,cols)
    for batch in _scan_chunks(source,cols,dtypes,250000):
        labels = batch.Label.to_numpy(np.int64)
        patterns = row_signatures(batch,cols)
        normals = labels==0
        numbers['source_normal_rows']+=int(normals.sum())
        numbers['source_attack_rows']+=int((~normals).sum())
        numbers['normal_rows_matching_any_historical_signature']+=len(matching_positions(unique_old,patterns[normals]))
        for mask, counts in [(normals,n_normal),(~normals,n_attack)]:
            np.add.at(counts,matching_positions(ids,patterns[mask]),1)
    if sum(numbers[k] for k in ['source_normal_rows','source_attack_rows'])!=source['row_count']:
        raise ValueError('Incomplete source traversal')
    if np.any(n_normal==0) or np.any(n_attack[np.searchsorted(ids,new_ids)]):
        raise ValueError('Selected normal pattern absent, or confirmation label conflict')
    numbers['normal_rows_with_new_signature']=numbers['source_normal_rows']-numbers['normal_rows_matching_any_historical_signature']
    numbers['old_normal_source_rows_selected']=len(old)
    numbers['old_normal_distinct_patterns_selected']=len(old_ids)
    numbers['old_normal_patterns_with_any_archive_label_conflict']=int((n_attack[np.searchsorted(ids,old_ids)]>0).sum())
    numbers['eligible_normal_patterns_sampled']=len(new_ids)
    numbers['archive_normal_rows_represented_by_confirmation']=int(n_normal[np.searchsorted(ids,new_ids)].sum())
    out.mkdir(parents=True,exist_ok=False)
    for role, group in list(old.groupby('role'))+[('confirmation',new)]:
        which = np.searchsorted(ids,pattern_ids(group))
        multiplicity = n_normal[which]
        # Retaining the source id supports alignment checks when joining scores separately.
        np.savez_compressed(out/f'{role}_normal_multiplicity.npz',source_row_index=group.source_row_index.to_numpy(np.int64),
                            pattern=ids[which],source_normal_records=multiplicity)
    (out/'archive-counts.json').write_text(json.dumps(numbers,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--domain-dir',required=True,type=Path)
    p.add_argument('--dataset',required=True)
    p.add_argument('--output',required=True,type=Path)
    args=p.parse_args(); main(args.domain_dir,args.dataset,args.output)
