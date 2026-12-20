"""Compare historical-pipeline string serialization with the portable-string replay package."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd

def main(a):
    reference=json.loads(a.metrics.read_text())
    report={}
    for d in reference["datasets"]:
        domain=d["dataset_id"];target=d["scores_sha256"]
        source=a.data/domain/f"{domain}_confirmation.csv.gz"
        with source.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=d["data_sha256"]:
                raise ValueError("Unverified historical source bytes")
        frame=pd.read_csv(source,dtype={"pattern_signature":str},low_memory=False)
        # Exact expressions at the historical scoring commit 637c5e3, preceding the portable-string patch.
        arrays={"labels":frame["Label"].to_numpy(dtype=np.int64),"attacks":frame["Attack"].astype(str).to_numpy(),
                "raw_attacks":frame["RawAttack"].astype(str).to_numpy(),"source_row_index":frame["source_row_index"].to_numpy(dtype=np.int64)}
        with np.load(a.replay/domain/f"{domain}_scores.npz",allow_pickle=False) as replay:
            for unit in d["models"]:
                k=f"{unit['method']}__seed_{unit['seed']}"
                arrays[k]=replay[k]
        a.out.mkdir(parents=True,exist_ok=True)
        path=a.out/f"{domain}_historical_strings.npz";np.savez_compressed(path,**arrays)
        with path.open("rb") as f: got=hashlib.file_digest(f,"sha256").hexdigest()
        report[domain]=dict(actual=got,expected=target,byte_identical=got==target,bytes=path.stat().st_size,attacks_dtype=str(arrays["attacks"].dtype))
    (a.out/"legacy-serialization-receipt.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ["metrics","data","replay","out"]:p.add_argument("--"+k,type=Path,required=True)
    main(p.parse_args())
