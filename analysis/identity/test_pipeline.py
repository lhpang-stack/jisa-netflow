import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from fiwae.netflow_preprocess import load_preprocessing_config, preprocess_grouped_dataset
from fiwae.provenance import sha256
from overlap_audit import ROLES, audit


class EndToEnd(unittest.TestCase):
    def test_role_order_unknown_categories_and_hard_projection(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            cfg=root/'pre.toml'
            cfg.write_text('''version=1
output_dtype="float32"
remove_constant_dimensions=true
exclude_columns=["source_row_index","pattern_signature","Label","role","Attack","DNS_QUERY_ID"]
categorical_columns=["protocol"]
bitmask_columns=["flags"]
roles=["ae_train","threshold_calibration","feature_weight","validation","test_balanced","test_natural"]
''')
            data=[]
            for i,role in enumerate(ROLES):
                for j in range(3):
                    data.append({'source_row_index':3*i+j,'role':role,'pattern_signature':f'{3*i+j+10240:016x}',
                                 'Label':int(i>1 and j==2),'Attack':'probe' if i>1 and j==2 else 'Benign',
                                 'DNS_QUERY_ID':3*i+j,'length':10+j,'protocol':j%2 if i==0 else 3+i,
                                 'flags':j%2, 'constant':10 if i==0 else i})
            g=root/'toy_grouped_roles.csv.gz'; pd.DataFrame(data).to_csv(g,index=False)
            meta=preprocess_grouped_dataset(g,root/'arrays',load_preprocessing_config(cfg),cfg)
            (root/'toy-metadata.json').write_text(json.dumps(meta))
            identity={'current_sha256':sha256(g),'exact_historical_bytes':False}
            (root/'arrays-receipt.json').write_text(json.dumps({'mismatches':[],'development_hash_mismatches':[],
                'group_identity':identity,'arrays_sha256':{p.name:sha256(p) for p in (root/'arrays').iterdir()}}))
            (root/'hard-support.json').write_text(json.dumps([
                {'dataset_id':'toy','seed':s,'selected_encoded_indices':[0]} for s in range(5)]))
            # Use the same transform-only interface as an independent confirmation frame.
            from fiwae.confirmation_guardrails import transform_confirmation_features
            confirmed=pd.DataFrame([data[1],data[2]]).drop(columns='role')
            confirmed['RawAttack']=confirmed['Attack']
            confirmed['source_row_index']=[999,1000]
            confirmed['pattern_signature']=['000000000000face','000000000000cafe']
            cp=root/'toy_confirmation.csv.gz'
            confirmed.to_csv(cp,index=False)
            X=transform_confirmation_features(confirmed,preprocessor_path=root/'arrays'/'preprocessor.joblib',
                keep_mask_path=root/'arrays'/'encoded_keep_mask.npy',preprocessing_config_path=cfg)
            for k,v in [('X',X),('y',confirmed.Label.to_numpy()),('source_row_index',confirmed.source_row_index.to_numpy())]:
                np.save(root/'arrays'/f'{k}_confirmation.npy',v)
            (root/'confirmation-recovery.json').write_text(json.dumps({'csv_identity':{'current_sha256':sha256(cp)},
                                          'selection_sha256':'synthetic'}))
            audit(root,'toy',root,root/'out')
            r=json.loads((root/'out'/'summary.json').read_text())['representations']
            self.assertEqual(len(r['full_float32']['pairs']),21)
            self.assertEqual(r['engineered_before_constant_removal']['pairs'][-3]['shared_distinct_vectors'],0)
            self.assertEqual(r['full_float32']['pairs'][-3]['shared_distinct_vectors'],3)
            self.assertEqual(r['hard_seed_0']['pairs'][0]['shared_distinct_vectors'],3)
            self.assertFalse(np.load(root/'out'/'full_float32_test_balanced_unseen.npy').any())
            self.assertFalse(np.load(root/'out'/'full_float32_confirmation_unseen.npy').any())


if __name__=='__main__':
    unittest.main()
