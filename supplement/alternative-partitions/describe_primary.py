"""Produce a four-row, denominator-bound digest of final alternative partition results."""
import argparse
from pathlib import Path
import json

import pandas as pd

from summarize_sensitivity import DOMAINS, SPLITS


def run(args):
    tables=args.tables
    source=pd.read_csv(tables/'units.csv')
    purified=pd.read_csv(tables/'purified_units.csv')
    if len(source.groupby(['domain','outer_seed','inner_seed']))!=20 or len(purified.groupby(['domain','outer_seed','inner_seed']))!=20:
        raise ValueError('Final results require twenty model seed comparisons')
    def readout(table,track,cohort,operating):
        subset=table[(table.track==track)&(table.cohort==cohort)&(table.threshold_label==operating)]
        rows=[]
        for domain in DOMAINS:
            for outer in SPLITS:
                g=subset[(subset.domain==domain)&(subset.outer_seed==outer)]
                if len(g)!=15: raise ValueError('Need five seeds per method')
                if (g.groupby('inner_seed').n.nunique()!=1).any():
                    raise ValueError('Methods must share evaluation rows at a given seed')
                recap=g.pivot(index='inner_seed',columns='method',values='recall')
                fpr=g.pivot(index='inner_seed',columns='method',values='fpr')
                out={'domain':domain,'outer':outer,'cohort':cohort,'track':track,'operating':operating,
                     'normal_range':[int(g.n_normal.min()),int(g.n_normal.max())],
                     'attack_range':[int(g.n_attack.min()),int(g.n_attack.max())],
                     'recall':{key:float(recap[key].mean())for key in ['ordinary','rf','hard']},
                     'fpr':{key:float(fpr[key].mean())for key in ['ordinary','rf','hard']},
                     'fpr_range_by_method':{k:[float(fpr[k].min()),float(fpr[k].max())]for k in ['ordinary','rf','hard']},
                     'contrasts':{}}
                for a,b in [('rf','ordinary'),('hard','ordinary'),('rf','hard')]:
                    d=recap[a]-recap[b]
                    out['contrasts'][a+'_minus_'+b]={'mean':float(d.mean()),'range':[float(d.min()),float(d.max())],
                              'n_positive':int((d>0).sum()),'n_negative':int((d<0).sum()),'n_zero':int((d==0).sum())}
                rows.append(out)
        return rows
    res={'primary':readout(source,'test_balanced','all','1pct'),
         'original_choice_common_unexposed':readout(source,'test_balanced','common_unexposed','1pct'),
         'purified_1pct':readout(purified,'test_balanced','common_unexposed','1pct'),
         'natural_1pct':readout(source,'test_natural','all','1pct'),
         'balanced_5pct':readout(source,'test_balanced','all','5pct')}
    (tables/'main_readout.json').write_text(json.dumps(res,sort_keys=True,indent=2)+'\n')
    text=['# Alternate-partition sensitivity at the nominal 1% operating point','',
          'Each of the four partitions retains all 285,000 historical exploratory rows. Each balances the test role to 30,000 attacks and 30,000 normal observations. The preprocessing transform is fitted anew on the 50,000 normal training-role observations. The same five inner seeds are paired within each partition. The two partitions of each domain reuse the same row pool.','',
          '| Domain | Outer seed | AE recall | GC recall | Hard recall | GC − AE | Positive seed pairs | Hard − AE | Positive seed pairs | GC − hard |',
          '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    names={DOMAINS[0]:'CSE',DOMAINS[1]:'ToN'}
    for k in res['primary']:
        c=k['contrasts']; r=k['recall']
        text.append(f"| {names[k['domain']]} | {k['outer']} | {r['ordinary']:.4f} | {r['rf']:.4f} | {r['hard']:.4f} | {c['rf_minus_ordinary']['mean']:+.4f} | {c['rf_minus_ordinary']['n_positive']}/5 | {c['hard_minus_ordinary']['mean']:+.4f} | {c['hard_minus_ordinary']['n_positive']}/5 | {c['rf_minus_hard']['mean']:+.4f} |")
    text.extend(['','The following evaluation repeats calibration and candidate selection after excluding overlaps in development roles. The selected models are compared on the same retained test rows within each inner seed. The retained population can vary with the selected hard support.','',
             '| Domain | Outer seed | Retained attacks (range) | Retained normal (range) | GC − AE | Hard − AE | GC − hard |',
             '|---|---:|---:|---:|---:|---:|---:|'])
    for k in res['purified_1pct']:
        share=lambda nums:'–'.join(map(str,nums)) if nums[0]!=nums[1] else str(nums[0])
        c=k['contrasts']
        text.append(f"| {names[k['domain']]} | {k['outer']} | {share(k['attack_range'])} | {share(k['normal_range'])} | {c['rf_minus_ordinary']['mean']:+.4f} | {c['hard_minus_ordinary']['mean']:+.4f} | {c['rf_minus_hard']['mean']:+.4f} |")
    text.extend(['','All effects in both tables are differences in absolute recall. Detailed seed-specific confusion counts, observed FPRs at both operating points, standardized partial AUCs, and family denominators are in the companion CSV files. The 20 outer/inner combinations provide four separate five-seed summaries. Early-stopping overlap is quantified separately in early_stopping_cohort.csv.'])
    (tables/'main_readout.md').write_text('\n'.join(text)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tables',type=Path,required=True)
    run(p.parse_args())
