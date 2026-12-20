"""Reassign the six exploratory roles as whole original 41-field pattern blocks."""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd

from fiwae.netflow_preprocess import load_preprocessing_config, preprocess_grouped_dataset
from fiwae.provenance import sha256
from fiwae.role_grouping import group_roles_by_pattern


def run(args):
    source = args.source / args.domain
    grouped_path = source / f'{args.domain}_grouped_roles.csv.gz'
    sampled_path = source / f'{args.domain}_roles.csv.gz'
    provenance = json.loads((source / 'arrays-receipt.json').read_text())
    if provenance['mismatches'] or provenance['development_hash_mismatches']:
        raise ValueError('Historical exploratory inputs have not passed reconstruction checks')
    if sha256(grouped_path) != provenance['group_identity']['current_sha256']:
        raise ValueError('Changed exploratory pool')
    pool = pd.read_csv(grouped_path, usecols=['source_row_index', 'role', 'pattern_signature'],
                       dtype={'pattern_signature': str}).set_index('source_row_index', verify_integrity=True)
    # Use the once-parsed original candidate values for hashing. Restrict to historical
    # post-grouped row indices and use their final roles as the quota targets.
    source_rows = pd.read_csv(sampled_path)
    frame = source_rows[source_rows.source_row_index.isin(pool.index)].copy()
    if len(frame) != len(pool) or not frame.source_row_index.is_unique:
        raise ValueError('Source rows do not match the fixed six-role population')
    frame['role'] = frame.source_row_index.map(pool.role)
    grouped, report = group_roles_by_pattern(frame, args.outer_seed, args.domain)
    reference = pool.loc[grouped.source_row_index]
    if not np.array_equal(grouped.pattern_signature, reference.pattern_signature):
        raise ValueError('One or more original raw pattern identities changed')
    if report['pattern_role_overlap_count'] or report['label_conflict_rows_removed']:
        raise ValueError('Partition violates the original block membership')
    dest = args.out / str(args.outer_seed) / args.domain
    dest.mkdir(parents=True, exist_ok=False)
    output_file = dest / f'{args.domain}_grouped_roles.csv.gz'
    with output_file.open('wb') as f:
        with gzip.GzipFile(fileobj=f, mode='wb', mtime=0) as g:
            grouped.to_csv(g, index=False, encoding='utf-8')
    profile = preprocess_grouped_dataset(output_file, dest / 'arrays',
                                         load_preprocessing_config(args.config), args.config)
    transition = pd.crosstab(reference.role.to_numpy(), grouped.role.to_numpy())
    missing_ids = np.setdiff1d(pool.index.to_numpy(), grouped.source_row_index.to_numpy())
    missing_ids = np.asarray(missing_ids, dtype='<i8')
    np.save(dest / 'omitted_pool_indices.npy', missing_ids)
    if profile['fit_role'] != 'ae_train' or np.any(np.load(dest / 'arrays/y_ae_train.npy') != 0):
        raise ValueError('Invalid preprocessing fit role')
    # The original grouping helper increments its legacy diagnostic twice for rows
    # that do not fit any remaining quota. Use actual set differences for attrition.
    result = {
        'domain': args.domain, 'outer_seed': args.outer_seed, 'pool_size': len(pool),
        'assigned_rows': len(grouped), 'unassigned_rows': len(missing_ids),
        'unassigned_sha256': sha256(dest / 'omitted_pool_indices.npy'),
        'original_grouped_sha256': sha256(grouped_path),
        'array_count_verification': 'six exploratory roles only',
        'preprocessing_fit_role': profile['fit_role'],
        'role_sizes_by_label': report['actual_binary_role_counts'],
        'pattern_role_overlap_count': report['pattern_role_overlap_count'],
        'role_transition_counts': transition.to_dict(orient='index'),
        'rows_changing_roles': int((reference.role.to_numpy() != grouped.role.to_numpy()).sum()),
        'retained_dimensions': profile['retained_dimension_count'],
        'preprocessing_config_sha256': sha256(args.config),
        'partition_sha256': sha256(output_file),
    }
    (dest / 'partition.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ['source','out','config']:
        parser.add_argument('--' + key, required=True, type=Path)
    parser.add_argument('--outer-seed', required=True, type=int, choices=[20261125,20261126])
    parser.add_argument('--domain', required=True, choices=['nf_ton_iot_v2','nf_cse_cic_ids2018_v2'])
    run(parser.parse_args())
