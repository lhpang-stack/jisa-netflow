"""Describe RF mass and support variation between the two alternative role partitions."""
import argparse
import itertools
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from summarize_sensitivity import DOMAINS, INNER, SPLITS


def load(p):
    return json.loads(p.read_text())


def top(mass,fraction):
    ranks=sorted(mass,key=lambda g:(-mass[g],g))
    return set(ranks[:math.ceil(fraction*len(ranks))])


def jaccard(a,b):
    return len(a&b)/len(a|b) if a or b else None


def rank_correlation(a,b):
    common=sorted(a.keys()&b.keys())
    ra=rankdata([a[k] for k in common],method='average')
    rb=rankdata([b[k] for k in common],method='average')
    return float(np.corrcoef(ra,rb)[0,1]) if np.ptp(ra)>0 and np.ptp(rb)>0 else None


def make_pair(domain,mode,unit_a,unit_b):
    oa,ia,a,sa=unit_a
    ob,ib,b,sb=unit_b
    ta,tb=top(a,.25),top(b,.25)
    return dict(domain=domain,comparison=mode,outer_a=oa,inner_a=ia,outer_b=ob,inner_b=ib,
                groups_a=len(a),groups_b=len(b),groups_in_common=len(a.keys()&b.keys()),
                spearman_floor_ties_average=rank_correlation(a,b),
                k_a=len(ta),k_b=len(tb),top25_intersection=len(ta&tb),top25_union=len(ta|tb),
                top25_jaccard=jaccard(ta,tb),hard_selected_intersection=len(sa&sb),
                hard_selected_union=len(sa|sb),hard_selected_jaccard=jaccard(sa,sb))


def run(args):
    units=[]; pairs=[]
    for domain in DOMAINS:
        bound={}
        for outer in SPLITS:
            for inner in INNER:
                folder=args.base/'results'/str(outer)/domain/f'seed_{inner}'
                if not (folder/'complete.json').exists():
                    if args.partial:continue
                    raise ValueError(f'Incomplete fit {folder}')
                selected=load(folder/'selected.json'); m=load(folder/'rf_mass.json')
                soft=load(folder/'rf'/f'candidate_{selected["rf"]:.2f}.json')
                hard=load(folder/'hard'/f'candidate_{selected["hard"]:.2f}.json')
                retained=set(hard['support'])
                if retained!=top(m,selected['hard']):
                    raise ValueError('RF group-ID rank differs from frozen hard pipeline')
                vec=np.array(list(m.values()),np.float64); share=vec/vec.sum()
                top_groups=top(m,.25)
                units.append(dict(domain=domain,outer_seed=outer,inner_seed=inner,groups=len(m),
                       groups_at_floor=int(np.isclose(vec,.05,atol=1e-15,rtol=0).sum()),
                       rf_effective_groups_inverse_simpson=1/(share@share),
                       mass_fraction_top_quarter=sum(m[g]for g in top_groups)/vec.sum(),
                       lambda_selected=selected['rf'],hard_fraction_selected=selected['hard'],
                       hard_groups=len(retained),full_width=soft['width'],hard_width=hard['width'],
                       full_parameters=soft['parameters'],hard_parameters=hard['parameters']))
                bound[(outer,inner)]=(outer,inner,m,retained)
        for i in INNER:
            if all((o,i)in bound for o in SPLITS):
                pairs.append(make_pair(domain,'between_outer_same_inner',*[bound[o,i] for o in SPLITS]))
        for o in SPLITS:
            for a,b in itertools.combinations(INNER,2):
                if (o,a)in bound and(o,b)in bound:
                    pairs.append(make_pair(domain,'within_outer_different_inner',bound[o,a],bound[o,b]))
    args.out.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(units).to_csv(args.out/'selected_allocation.csv',index=False,lineterminator='\n')
    pd.DataFrame(pairs).to_csv(args.out/'allocation_stability.csv',index=False,lineterminator='\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--partial',action='store_true')
    args=p.parse_args();run(args)
