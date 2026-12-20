import tempfile
from pathlib import Path
import unittest

import numpy as np

from partition_overlap import Interner, canonical_block
from summarize_sensitivity import metrics


class SensitivityChecks(unittest.TestCase):
    def test_signed_zero_is_equal_at_network_input(self):
        with tempfile.TemporaryFile() as file:
            c = Interner(file)
            values = canonical_block(np.array([[-0.,1.],[+0.,1.],[+0.,2.]],np.float32))
            self.assertEqual([c.encode(v) for v in values],[0,0,1])

    def test_row_projection_can_introduce_overlap(self):
        rows=np.array([[1.,3.],[1.,4.],[2.,4.]],np.float32)
        with tempfile.TemporaryFile() as f:
            code=Interner(f)
            self.assertEqual([code.encode(v) for v in rows],[0,1,2])
        with tempfile.TemporaryFile() as f:
            code=Interner(f)
            self.assertEqual([code.encode(v) for v in np.ascontiguousarray(rows[:,:1])],[0,0,1])

    def test_tie_threshold_and_empty_single_class(self):
        y=np.array([0,1,1]); s=np.array([1.,1.,0.])
        all_rows=metrics(y,s,1.,np.ones(3,bool))
        self.assertEqual((all_rows['fp'],all_rows['tp']),(1,1))
        no_rows=metrics(y,s,1.,np.zeros(3,bool))
        self.assertIsNone(no_rows['pauc_1pct'])
        self.assertIsNone(no_rows['fpr'])
        attacks=metrics(y,s,1.,y==1)
        self.assertEqual(attacks['recall'],.5)
        self.assertIsNone(attacks['pauc_1pct'])

    def test_nonfinite_representation_fails(self):
        with self.assertRaises(ValueError): canonical_block(np.array([[np.nan]]))


if __name__=='__main__':
    unittest.main()
