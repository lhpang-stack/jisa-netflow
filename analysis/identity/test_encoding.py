import unittest
import numpy as np
import pandas as pd

from overlap_audit import exact_codes
from refine_encoding import compact_blocks


class FrozenCategory:
    def transform(self,x):
        n=x['numeric'].to_numpy(np.float64)
        c=x['cat'].to_numpy()
        return np.column_stack([np.log1p(n),c==1,c==2]).astype(np.float64)


class EncodedIdentity(unittest.TestCase):
    def test_compact_distinguishes_category_identity_and_unknown_from_float_rounding(self):
        data=pd.DataFrame({'numeric':[2.,2.+1e-9,2.,2.], 'cat':[3,4,2,1]})
        p=FrozenCategory(); x=p.transform(data).astype(np.float32)
        meta={'numeric_columns':['numeric'],'categorical_columns':['cat'],'encoded_feature_groups':{'numeric':[0],'cat':[1,2]}}
        ids=exact_codes({'role':compact_blocks(data,x,p,np.ones(3,bool),meta,'encoded_float64')})['role']
        self.assertEqual(len(np.unique(ids)),4)
        self.assertEqual(len(exact_codes({'r':[x]})['r']),4)
        self.assertEqual(len(np.unique(exact_codes({'r':[x]})['r'])),3)
        x[0,0]+=1.
        with self.assertRaises(ValueError):
            list(compact_blocks(data,x,p,np.ones(3,bool),meta,'encoded_float64'))


if __name__=='__main__':
    unittest.main()
