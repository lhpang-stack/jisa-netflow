"""Project the four detailed per-domain audits into supplement-ready tables and a lightweight receipt."""
import argparse
import csv
import itertools
import json
from pathlib import Path

DOMAINS = ['nf_bot_iot_v2','nf_cse_cic_ids2018_v2','nf_ton_iot_v2','nf_unsw_nb15_v2']


def read(path):
    return json.loads(path.read_text())


def table(path, rows):
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def assemble(root, out):
    pair_rows=[]; union_rows=[]; role_rows=[]; composition=[]; receipt={}; precision_rows=[]
    for ds in DOMAINS:
        base=root/ds
        files=['arrays-receipt.json',f'{ds}_grouping.json','input-overlap/summary.json']
        if ds in ['nf_ton_iot_v2','nf_cse_cic_ids2018_v2']:
            files+=['confirmation-recovery.json','source-frequency/archive-counts.json']
        loaded={s:read(base/s) for s in files}
        old=loaded[f'{ds}_grouping.json']; arr=loaded['arrays-receipt.json']
        receipt[ds]={'grouped':arr['group_identity'],'dev_npy_files_verified':len(arr['development_files_expected'])-len(arr['development_hash_mismatches']),
                     'role_shape_and_features_checks':arr['mismatches'],
                     'original_runtime':arr['original_runtime'],'reconstructed_runtime':arr['reconstruction_runtime'],
                     'within_285k_label_conflicts_removed':old['label_conflict_rows_removed'],
                     'within_285k_conflicting_attack_name_patterns':old['attack_conflict_pattern_count']}
        if 'confirmation-recovery.json' in loaded:
            con=loaded['confirmation-recovery.json']
            receipt[ds]['confirmation_selection_sha256']=con['selection_sha256']
            receipt[ds]['confirmation_csv']=con['csv_identity']
            receipt[ds]['final_bounded_candidate_family_conflicts_removed']=con['selection']['candidate_conflicts_removed']
            receipt[ds]['source_counts']=loaded['source-frequency/archive-counts.json']
        import pandas as pd
        df=pd.read_csv(base/f'{ds}_grouped_roles.csv.gz',usecols=['role','Label','Attack'])
        for (role,label,attack),n in df.groupby(['role','Label','Attack']).size().items():
            composition.append({'dataset':ds,'role':role,'label':label,'source_attack':attack,'records':int(n)})
        representations=loaded['input-overlap/summary.json']['representations']
        extra=read(base/'refined-overlap.json')
        receipt[ds]['chunked_transform_verified_float32_rows']=extra['checked_float32_rows']
        all_stages={**representations,**extra['representations']}
        for stage in ['historical_41_field_signature','raw_40_without_dns_id','engineered_before_constant_removal',
                      'engineered_nonempty_groups','encoded_categories_raw_numerics','encoded_float64','full_float32']:
            for role,item in all_stages[stage]['evaluation_overlap_against_role_union'].items():
                for label,counts in item['evaluation_rows'].items():
                    precision_rows.append(dict(dataset=ds,role=role,representation=stage,stratum=label,**counts))
        for name,report in representations.items():
            nroles=len(report['by_role'])
            if len(report['pairs']) != len(list(itertools.combinations(range(nroles),2))):
                raise ValueError('Missing role pairs')
            for pair in report['pairs']:
                row={k:pair[k] for k in ['left','right','shared_distinct_vectors']}
                for side in ['left','right']:
                    for label in ['all','normal','attack']:
                        record=pair[side+'_affected'][label]
                        for unit in ['rows','shared_rows','distinct_shared_vectors']:
                            row[f'{side}_{label}_{unit}']=record[unit]
                pair_rows.append({'dataset':ds,'representation':name,**row})
            for role,report_union in report['evaluation_overlap_against_role_union'].items():
                for label,counts in report_union['evaluation_rows'].items():
                    union_rows.append({'dataset':ds,'representation':name,'evaluated_role':role,
                             'reference_roles':' + '.join(report_union['reference_roles']),'label':label,**counts})
            for role,groups in report['by_role'].items():
                for label,counts in groups.items():
                    role_rows.append({'dataset':ds,'representation':name,'role':role,'label':label,
                             **{k:v for k,v in counts.items() if k!='multiplicity_histogram'}})
    out.mkdir(exist_ok=False,parents=True)
    table(out/'encoding-coarsening.csv',precision_rows)
    table(out/'pairwise-input-overlap.csv',pair_rows)
    table(out/'evaluation-overlap.csv',union_rows)
    table(out/'within-role-multiplicity.csv',role_rows)
    table(out/'role-by-source-family.csv',composition)
    (out/'replay-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    args=p.parse_args();assemble(args.data,args.output)
