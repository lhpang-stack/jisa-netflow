import gzip
import hashlib
import io
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from archive_multiplicity import matching_positions
from overlap_audit import describe, encoded_blocks, exact_codes, raw_blocks
from replay_identity import bind_gzip


class Patterns(unittest.TestCase):
    def test_multiplicity_out_of_range_gaps_and_repetitions(self):
        np.testing.assert_array_equal(matching_positions(np.array([2,5,8]),np.array([9,1,2,5,3,4,5,8])),
                                      np.array([0,1,1,2]))

    def test_bytes_collapse_rounding_and_ignore_signed_zero(self):
        raw={'x':pd.DataFrame({'v':[1.0+1e-10,-0.0],'n':np.array([1,2],np.int64)}),
             'y':pd.DataFrame({'v':[1.0,0.0],'n':np.array([1,2],np.int64)})}
        before=exact_codes({k:raw_blocks(v,['v','n']) for k,v in raw.items()})
        self.assertNotEqual(before['x'][0],before['y'][0])
        self.assertEqual(before['x'][1],before['y'][1])
        after=exact_codes({k:encoded_blocks(v.to_numpy(dtype=np.float32),None) for k,v in raw.items()})
        np.testing.assert_array_equal(after['x'],after['y'])

    def test_uint_sized_integral_features_stay_distinct(self):
        raw=pd.DataFrame({'id':np.array([2**54,2**54+1],np.int64),'v':[0.0,0.0]})
        result=exact_codes({'r':raw_blocks(raw,['id','v'])})['r']
        self.assertNotEqual(result[0],result[1])

    def test_projection_and_label_specific_affected_denominators(self):
        a=np.array([[0.,3.],[1.,3.],[1.,3.]],dtype=np.float32)
        b=np.array([[0.,2.],[0.,1.],[2.,4.]],dtype=np.float32)
        ids=exact_codes({r:encoded_blocks(v,[0]) for r,v in [('x',a),('y',b)]})
        report=describe(ids,{'x':np.array([0,1,1]),'y':np.array([0,1,1])})
        pair=report['pairs'][0]
        self.assertEqual(pair['shared_distinct_vectors'],1)
        self.assertEqual(pair['right_affected']['all']['shared_rows'],2)
        self.assertEqual(pair['right_affected']['attack']['shared_row_fraction'],.5)
        self.assertEqual(report['by_role']['x']['attack']['max_multiplicity'],2)
        full=exact_codes({r:encoded_blocks(v,None) for r,v in [('x',a),('y',b)]})
        self.assertEqual(len(np.intersect1d(full['x'],full['y'])),0)

    def test_nonfinite_refusal_and_empty_stratum(self):
        with self.assertRaises(ValueError):
            exact_codes({'r':[np.array([[np.nan]],np.float32)]})
        report=describe({'a':np.array([0]),'b':np.array([1])},{'a':np.array([0]),'b':np.array([0])})
        self.assertIsNone(report['pairs'][0]['left_affected']['attack']['shared_row_fraction'])

    def test_eval_union_never_counts_same_affected_row_twice(self):
        codes={r:np.array([0]) for r in ['ae_train','threshold_calibration','feature_weight','validation']}
        codes['test_balanced']=np.array([0,1])
        report=describe(codes,{k:np.zeros_like(v) for k,v in codes.items()})
        self.assertEqual(report['evaluation_overlap_against_role_union']['test_balanced']['evaluation_rows']['all']['shared_rows'],1)

    def test_gzip_header_match_requires_full_file_digest(self):
        def data(mtime):
            b=io.BytesIO()
            with gzip.GzipFile(fileobj=b,filename='x.csv',mode='wb',mtime=mtime) as f:
                f.write(b'abc')
            return b.getvalue()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.gz';p.write_bytes(data(1000)); hist={p.name:[[p.stat().st_size,994]]}
            no_match=bind_gzip(p,'0'*64,hist)
            self.assertFalse(no_match['exact_historical_bytes'])
            self.assertEqual(p.read_bytes(),data(1000))
            matched=bind_gzip(p,hashlib.sha256(data(990)).hexdigest(),hist)
            self.assertTrue(matched['exact_historical_bytes'])
            self.assertEqual(matched['restored_header_mtime'],990)
            self.assertEqual(p.read_bytes(),data(990))


if __name__=='__main__':
    unittest.main()
