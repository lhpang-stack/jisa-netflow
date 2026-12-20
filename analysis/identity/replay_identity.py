"""Replay row selection and transform in a separate directory using code at the submission tag."""
import argparse
import gzip
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from fiwae.netflow_audit import audit_archive, load_registry, sha256_file
from fiwae.netflow_prepare import (
    _attack_counts_from_report, build_role_quotas, load_sampling_config,
    materialize_selection, select_indices,
)
from fiwae.netflow_preprocess import load_preprocessing_config, preprocess_grouped_dataset
from fiwae.role_grouping import group_roles_by_pattern

CSE = 'nf_cse_cic_ids2018_v2'
TON = 'nf_ton_iot_v2'
EXPECTED = {
    CSE: ('7a30d4f323112058be6ae3ccb4b9a749e54991c9309ca06f426e91182395d1b0',
          '173846f4e45ebb484eb23e4285cdb0110e9a22372b07a5c3ae165d418522a102'),
    TON: ('b9da7235b2eebc954c2b77ac7f199f494c1a69dd9480117491d004e82bee271a',
          'f176bd3e3b5c4787c9388df262e4d3decdb3195eb96a721ea6b2a49f00fadea9'),
}


def load(path):
    return json.loads(path.read_text())


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n')


def bind_gzip(path, expected, historical):
    """Try only header mtime candidates; only an exact historical SHA match authorizes patch."""
    before = sha256_file(path)
    with gzip.open(path, 'rb') as f:
        payload = hashlib.file_digest(f, 'sha256').hexdigest()
    result = {'file': path.name, 'current_sha256': before, 'expected_sha256': expected,
              'decompressed_sha256': payload, 'exact_historical_bytes': before == expected}
    if result['exact_historical_bytes']:
        return result
    with path.open('rb') as f:
        header = f.read(10)
        if len(header) != 10 or header[:2] != b'\x1f\x8b':
            raise ValueError(path)
        tail = f.read()
    for size, end in historical.get(path.name, []):
        if size != path.stat().st_size:
            continue
        for sec in range(end + 2, end - 180, -1):
            new_header = header[:4] + sec.to_bytes(4, 'little') + header[8:]
            digest = hashlib.sha256(new_header)
            digest.update(tail)
            if digest.hexdigest() == expected:
                with path.open('r+b') as f:
                    f.write(new_header)
                if sha256_file(path) != expected:
                    raise IOError(path)
                return dict(result, current_sha256=expected, exact_historical_bytes=True,
                            restored_header_mtime=sec, before_sha256=before)
    return result


def run(args):
    dataset = args.dataset
    base = args.work / dataset
    base.mkdir(parents=True, exist_ok=True)
    conf = args.configs
    evidence = args.evidence
    original = load(evidence / f'{dataset}-metadata.json')
    historical = load(Path(__file__).with_name('historical-gzip.json'))
    grouped = base / f'{dataset}_grouped_roles.csv.gz'
    grouping = base / f'{dataset}_grouping.json'
    reg = load_registry(conf / 'netflow_v2_datasets.toml', Path('.'))
    entry = replace(next(x for x in reg.datasets if x.dataset_id == dataset),
                    archive=args.archive.resolve())
    gold = next(x for x in load(evidence / 'source-archive-digests.json')['reports']
                if x['title'] == entry.title)
    if sha256_file(entry.archive) != gold['archive_sha256']:
        raise ValueError('Source ZIP differs from 2026-08-27 digest')
    if args.stage == 'roles':
        if grouped.exists() or grouping.exists():
            raise FileExistsError(grouped)
        cfg = load_sampling_config(conf / 'netflow_v2_sampling.toml')
        quotas = build_role_quotas(*_attack_counts_from_report(gold), cfg)
        selected = select_indices(entry, reg, quotas, cfg)
        intermediate = base / f'{dataset}_roles.csv.gz'
        materialize_selection(entry, selected, cfg, intermediate)
        frame, report = group_roles_by_pattern(pd.read_csv(intermediate), cfg.seed, dataset)
        temporary = grouped.with_suffix(grouped.suffix + '.tmp')
        with gzip.open(temporary, 'wt', encoding='utf8', newline='') as dest:
            frame.to_csv(dest, index=False)
        temporary.replace(grouped)
        if report['actual_role_counts'] != {r: s[0] for r,s in original['role_shapes'].items()}:
            raise ValueError('Historical outer role counts disagree')
        receipt = bind_gzip(grouped, original['source_sha256'], historical)
        write(grouping, {**report, 'output_sha256': receipt['current_sha256'],
                         'source_archive_sha256':gold['archive_sha256'], 'identity':receipt})
        return
    if sha256_file(grouped) != load(grouping)['output_sha256']:
        raise ValueError('Grouped file modified')
    if args.stage == 'arrays':
        cfg_path = conf / 'netflow_v2_preprocessing.toml'
        if sha256_file(cfg_path) != original['preprocessing_config_sha256']:
            raise ValueError('Mismatched preprocessing configuration')
        metadata = preprocess_grouped_dataset(grouped, base / 'arrays',
                                              load_preprocessing_config(cfg_path), cfg_path)
        checks = ['role_shapes','encoded_feature_names','encoded_feature_groups',
                  'unknown_category_rates','excluded_columns','numeric_columns',
                  'categorical_columns','removed_constant_dimension_count']
        differences = [k for k in checks if original[k] != metadata[k]]
        hashes = {p.name:sha256_file(p) for p in sorted((base/'arrays').iterdir())}
        target = load(Path(__file__).with_name('historical-dev-sha256.json'))[dataset]
        hash_mismatches = [f for f,h in target.items() if hashes.get(f)!=h]
        write(base/'arrays-receipt.json', {'development_files_expected':target,
            'development_hash_mismatches':hash_mismatches, 'fit_role':'ae_train','original_runtime': original['runtime'],
            'reconstruction_runtime':metadata['runtime'], 'checked':checks, 'mismatches':differences,
            'group_identity':load(grouping)['identity'],
            'arrays_sha256':hashes})
        if differences or hash_mismatches:
            raise ValueError(f'Historical checks disagree: {differences}, {hash_mismatches}')
        return
    from fiwae.confirmation_generation import materialize_confirmation_selection, select_confirmation_sources
    from fiwae.confirmation_pipeline import load_confirmation_config
    from fiwae.confirmation_guardrails import transform_confirmation_features, validate_confirmation_frame
    from fiwae.confirmation_pattern_capacity import _load_grouped_evidence
    config_file = conf/'netflow_v2_confirmation_v3.toml'
    if sha256_file(config_file) != 'c261e4b281fcfb90941b66b8ef7227f631670a3a43b9f51ac3c8a269b4587cbc':
        raise ValueError('Mismatched 0063 configuration')
    cfg = load_confirmation_config(config_file)
    spec = next(s for s in cfg.datasets if s.dataset_id == dataset)
    report = audit_archive(entry,reg,cfg.chunk_size)
    if any(gold[k] != report[k] for k in gold):
        raise ValueError('Historical source audit discrepancy')
    write(base/'source-report.json',report)
    selection, diagnostics = select_confirmation_sources(
        report, grouped, grouping, quotas=spec.quotas, seed=cfg.seed, chunk_size=cfg.chunk_size,
        reserve_multiplier=cfg.reserve_multiplier, source_attacks_by_family=spec.source_attacks_by_family,
        candidate_limit_overrides=spec.candidate_limits)
    sel = base / f'{dataset}_selection.csv'
    selection.to_csv(sel, index=False)
    if sha256_file(sel) != EXPECTED[dataset][0]:
        raise ValueError('Selection differs from original row-level hash')
    path = base / f'{dataset}_confirmation.csv.gz'
    materialize_confirmation_selection(report, grouping, selection, path, chunk_size=cfg.chunk_size,
                                       source_attacks_by_family=spec.source_attacks_by_family)
    receipt = bind_gzip(path, EXPECTED[dataset][1], historical)
    frame = pd.read_csv(path, dtype={'pattern_signature':str},low_memory=False)
    source, _, patterns, _, _ = _load_grouped_evidence(grouped,grouping)
    validate_confirmation_frame(frame, old_source_rows=source,old_pattern_signatures=patterns,
                                quotas=spec.quotas,source_attacks_by_family=spec.source_attacks_by_family)
    if not frame[list(selection.columns[:-1])].equals(selection.iloc[:,:-1]):
        raise ValueError('Selection differs from materialized rows')
    write(base/'confirmation-recovery.json', {'purpose':'post-review row identity reconstruction',
          'selection_sha256':sha256_file(sel),'csv_identity':receipt, 'selection':diagnostics,
          'models_loaded':False, 'historical_artifact_manifest_available':False})
    if not (base/'arrays-receipt.json').exists() or any(load(base/'arrays-receipt.json')[k] for k in ('mismatches','development_hash_mismatches')):
        raise ValueError('Verified reconstruction of exploratory preprocessing required')
    a = base/'arrays'
    X = transform_confirmation_features(frame, preprocessor_path=a/'preprocessor.joblib',
        keep_mask_path=a/'encoded_keep_mask.npy', preprocessing_config_path=a/'resolved_preprocessing.toml')
    np.save(a/'X_confirmation.npy',X)
    for name, values in [('y',frame.Label.to_numpy(np.int64)),
                         ('attack',frame.Attack.to_numpy(dtype=str)),
                         ('source_row_index', frame.source_row_index.to_numpy(np.int64))]:
        np.save(a/f'{name}_confirmation.npy',values)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=['roles','arrays','confirmation'])
    for k in ['work','archive','configs','evidence']:
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dataset',required=True)
    run(p.parse_args())
