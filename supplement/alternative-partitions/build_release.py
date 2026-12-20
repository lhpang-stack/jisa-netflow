"""Assemble compact alternative-partition code and summary evidence after all units finish."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def run(base,out):
    out.mkdir(exist_ok=False,parents=True)
    for name in ['README.md','prepare_partition.py','partition_overlap.py','summarize_sensitivity.py',
                 'summarize_purification.py','allocation_stability.py','audit_ae_holdout.py','test_sensitivity.py','describe_primary.py',
                 'run_partition.sh','run_selected_unit.sh','run_all_ready.sh','run_overlap.sh',
                 'audit_complete_models.sh','purify_complete_models.sh','build_release.py']:
        shutil.copyfile(base/name,out/name)
    tables=base/'tables'
    required=['units','families','paired_units','paired_summary','role_overlap','between_partition_overlap',
              'early_stopping_cohort','selected_allocation','allocation_stability','purified_units','purified_families','purified_development',
              'purified_paired_units','purified_paired_summary']
    (out/'tables').mkdir()
    for name in required:
        shutil.copyfile(tables/(name+'.csv'),out/'tables'/(name+'.csv'))
    for name in ['main_readout.md','main_readout.json']:
        shutil.copyfile(tables/name,out/'tables'/name)
    records={}
    for p in sorted(base.glob('partitions/*/*/partition.json')):
        tag=p.parent.relative_to(base/'partitions')
        dest=out/'units'/tag
        dest.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,dest/'partition.json')
        for sub in sorted(p.parent.glob('overlap/*.json')):
            (dest/'overlap').mkdir(exist_ok=True)
            shutil.copyfile(sub,dest/'overlap'/sub.name)
        for n in range(20260827,20260832):
            seed=f'seed_{n}'
            root=base/'results'/tag/seed
            pur=base/'purified'/tag/seed
            sub=dest/seed
            sub.mkdir()
            paths=['binding.json','rf_mass.json','selected.json','complete.json']
            paths.extend(str(x.relative_to(root)) for x in sorted(root.glob('*/candidate_*.json')))
            # Keep the seven candidate records, including development thresholds, full
            # fitted supports and checkpoint digests. Large checkpoints remain local.
            if len(paths)!=11:
                raise ValueError(f'Expected seven immutable candidate records: {root}')
            for item in paths:
                dest_file=sub/item
                dest_file.parent.mkdir(exist_ok=True)
                shutil.copyfile(root/item,dest_file)
            for filename in ['development-selection.json','purified-results.json']:
                shutil.copyfile(pur/filename,sub/filename)
            records[str(tag/seed)]={'training':digest(root/'complete.json'),'purified':digest(pur/'purified-results.json')}
    if len(records)!=20:
        raise ValueError('Need twenty complete partition/seed combinations')
    (out/'unit-receipts.json').write_text(json.dumps(records,indent=2,sort_keys=True)+'\n')
    payload=[p for p in sorted(out.rglob('*')) if p.is_file()]
    (out/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.relative_to(out)}\n' for p in payload))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();run(args.base,args.out)
