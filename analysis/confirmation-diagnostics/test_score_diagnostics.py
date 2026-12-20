import numpy as np
import pytest

from score_diagnostics import normal_tail, operating, reprojected_mask

def test_multiplicity_change_within_same_two_patterns():
    calibration=np.array([.0,.4,.8,1.0])
    rows=normal_tail(np.array([1.,1.,0.]),calibration,["a","a","b"],[4,4,6])
    point=next(p for p in rows["tail"] if p["calibration_quantile"]==.99)
    assert point["survival"]["role_records"]==pytest.approx(2/3)
    assert point["survival"]["equal_observed_signatures"]==.5
    assert point["survival"]["source_occurrences_of_observed_signatures"]==.4
    assert point["calibration_survival"]==.25

def test_ties_are_never_interpolated_into_an_attainable_threshold():
    y=np.array([0,0,1,1]);f=np.array(["Normal","Normal","a","b"])
    s=np.array([1.,0.,1.,2.]);k=np.ones(4,dtype=bool)
    result=operating(y,f,s,k,{"1pct":1.,"5pct":0.})
    assert result["fixed"]["1pct"]["fp"]==1
    assert all(p["recall"]==.5 and p["achieved"]==0 for p in result["common_fpr_diagnostic"])
    assert result["families"]["a"]["retained"]==1
    thin=operating(y,f,s,k&~np.array([0,0,1,0],dtype=bool),{"1pct":1.})
    assert thin["families"]["a"]["recall_1pct"] is None and thin["families_represented"]==1

def test_retrained_hard_support_and_signed_zero(tmp_path):
    for role in ["ae_train","threshold_calibration","feature_weight","validation","test_balanced","test_natural"]:
        np.save(tmp_path/f"X_{role}.npy",np.array([[-0.0,5.]],dtype="f4"))
    np.save(tmp_path/"X_confirmation.npy",np.array([[0.,-5.],[1.,5.]],dtype="f4"))
    assert reprojected_mask(tmp_path,"confirmation",[0]).tolist()==[False,True]
    assert reprojected_mask(tmp_path,"confirmation",[1]).tolist()==[True,False]

def test_invalid_multiplicities_raise():
    with pytest.raises(ValueError):
        normal_tail(np.array([1,1,0]),np.array([0,1]),[2,2,3],[1,1,1])
    with pytest.raises(ValueError):
        normal_tail(np.array([1,1,0]),np.array([0,1]),[2,2,3],[4,5,6])

def test_paired_signature_bootstrap_keeps_the_same_pattern_in_all_endpoints():
    from transfer_uncertainty import paired_intervals
    x=np.array([[1.,.25],[0.,.5]])
    point,ci=paired_intervals(x,[1,1],repetitions=50)
    assert np.allclose(point[2],0) and np.allclose(ci[:,2],0)
    point,ci=paired_intervals(x,[1,3],repetitions=50)
    assert point[1,0]==.25 and point[2,0]==-.25
