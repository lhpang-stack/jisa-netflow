"""Bind each role's ordered membership and label/attack annotations to compact release digests."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

import pandas as pd
from fiwae.provenance import sha256


def main(data,output):
    reports={}
    for base in sorted(data.iterdir()):
        ds=base.name
        g=base/f'{ds}_grouped_roles.csv.gz'
        receipt=json.loads((base/'arrays-receipt.json').read_text())
        if sha256(g)!=receipt['group_identity']['expected_sha256']:
            raise ValueError('Expected historical grouped input')
        frame=pd.read_csv(g,dtype={'pattern_signature':str},usecols=['source_row_index','pattern_signature','Label','Attack','role'])
        frames=dict(tuple(frame.groupby('role',sort=True)))
        cp=base/f'{ds}_confirmation.csv.gz'
        if cp.exists():
            frames['confirmation']=pd.read_csv(cp,dtype={'pattern_signature':str},
                                        usecols=['source_row_index','pattern_signature','Label','Attack'])
        rows={}
        for role,f in frames.items():
            if not f.source_row_index.is_monotonic_increasing or not f.source_row_index.is_unique:
                raise ValueError('Expected ascending unique source ordinals per role')
            canon=f[['source_row_index','pattern_signature','Label','Attack']].to_csv(index=False,lineterminator='\n')
            rows[role]={'rows':len(f),'ordered_identity_csv_sha256':hashlib.sha256(canon.encode('utf-8')).hexdigest(),
                        'normal':int((f.Label==0).sum()),'attack':int((f.Label==1).sum())}
        reports[ds]=rows
    doc={'encoding':'UTF-8 with LF, header source_row_index,pattern_signature,Label,Attack. '
                     'Decimal zero-based source ordinals, 16 lowercase hex digits for the historical split key, '
                     'archive labels for exploratory roles and semantic family names for confirmation; ascending source row.',
         'datasets':reports}
    output.write_text(json.dumps(doc,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();main(a.data,a.output)
