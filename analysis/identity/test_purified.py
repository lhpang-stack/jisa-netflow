import itertools
import unittest
import numpy as np
from historical_bounds import rate_bounds
from purified_eval import masks, summarize


class Purification(unittest.TestCase):
    def test_projected_cal_and_dev_exclude_all_previous_exposures(self):
        x={k:np.array(v,np.float32) for k,v in {'ae_train':[[1,0]],'feature_weight':[[2,9]],
                'threshold_calibration':[[1,9],[3,9],[3,9]],'validation':[[1,1],[2,1],[3,1],[4,1]]}.items()}
        refs={'threshold_calibration':['ae_train','feature_weight'],
              'validation':['ae_train','feature_weight','threshold_calibration']}
        narrow=masks(x,[0],refs); full=masks(x,None,refs)
        np.testing.assert_array_equal(narrow['threshold_calibration'],[False,True,True])
        np.testing.assert_array_equal(narrow['validation'],[False,False,False,True])
        self.assertTrue(full['validation'].all())

    def test_empty_strata_and_ties(self):
        y=np.array([1,1]);s=np.array([.25,.24]);r=summarize(y,s,np.array(['a','a']),.25)
        self.assertIsNone(r['fpr']);self.assertIsNone(r['standardized_pauc_1pct'])
        self.assertEqual(r['tp'],1);self.assertEqual(r['recall'],.5)

    def test_bounds_match_all_possible_retained_subsets(self):
        for n in range(1,7):
            for hits in range(n+1):
                y=[1]*hits+[0]*(n-hits)
                for keep in range(1,n+1):
                    possibilities=[sum(a)/keep for a in itertools.combinations(y,keep)]
                    self.assertEqual(rate_bounds(hits,n,keep),(min(possibilities),max(possibilities)))


if __name__=='__main__':
    unittest.main()
