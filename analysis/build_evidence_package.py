"""Create a reproducible supplementary ZIP from the verified post-review analysis."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def encode_member(archive, name, content):
    entry = ZipInfo(name, date_time=(2026, 11, 24, 0, 0, 0))
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, content, compress_type=ZIP_DEFLATED, compresslevel=7)


def package(root, target):
    supplement = root/"supplement"
    controls = json.loads((supplement/"matched-controls/verification.json").read_text())
    expected_cells = {(ds,seed) for ds in ("nf_bot_iot_v2","nf_ton_iot_v2","nf_cse_cic_ids2018_v2","nf_unsw_nb15_v2")
                      for seed in range(20260827,20260832)}
    if {(v["domain"],v["seed"]) for v in controls} != expected_cells or sum(v["checked_candidates"] for v in controls) != 860:
        raise ValueError("Incomplete control verification")
    partitions = json.loads((supplement/"alternative-partitions/unit-receipts.json").read_text())
    expected_outer={f"{outer}/{ds}/seed_{seed}" for outer in [20261125,20261126]
                    for ds in ["nf_cse_cic_ids2018_v2","nf_ton_iot_v2"] for seed in range(20260827,20260832)}
    if set(partitions)!=expected_outer:
        raise ValueError("Incomplete outer sensitivity")
    novelty = {(p.parent.name,int(p.stem.split("_")[1])) for p in (supplement/"control-novelty").glob("*/*.json")}
    if novelty != expected_cells:
        raise ValueError("Missing exposure comparisons")
    if json.loads((supplement/"purified-primary/verification.json").read_text())["cells"]!=20:
        raise ValueError("Incomplete purified evaluation")
    for name in ["matched-controls/common-fpr-contrasts.json","matched-controls/common-fpr-points.csv","targeted-holdout/sensitivity.csv", "matched-controls/additional-contrasts.json", "historical/recomputed-floor-audit.json",
                 "historical/reconstructed-confirmation-bindings.json", "historical/recomputed-family-closure.json"]:
        if not (supplement/name).is_file():
            raise ValueError(f"Missing {name}")
    selected = [root/"REPRODUCTION.md",root/"protocol/revision-environment.txt",
                root/"protocol/initial-driver.patch",root/"protocol/2026-11-24-analysis-plan.md",
                root/"protocol/2026-11-24-inner-holdout.md"]
    for tree in [root/"analysis", supplement]:
        selected.extend(p for p in tree.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name!=".DS_Store")
    blocked = {".pt",".pth",".npy",".npz",".joblib",".pyc",".pem",".key",".env",".log"}
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as base:
        new = Path(base)/"evidence.zip"
        hashes = {}
        with ZipFile(new,"w") as out:
            for path in sorted(selected):
                if path.suffix.lower() in blocked or path.is_symlink():
                    raise ValueError(f"Unexpected binary or symlink {path.name}")
                name=path.relative_to(root).as_posix()
                payload=path.read_bytes()
                encode_member(out,name,payload)
                hashes[name]=hashlib.sha256(payload).hexdigest()
            index="".join(f"{sha}  {name}\n" for name,sha in hashes.items())
            encode_member(out,"SHA256SUMS",index.encode())
        with ZipFile(new) as check:
            if check.testzip() or set(check.namelist())!={*hashes,"SHA256SUMS"}:
                raise ValueError("ZIP validation failed")
            for name, digest in hashes.items():
                if hashlib.sha256(check.read(name)).hexdigest()!=digest:
                    raise ValueError(f"Digest mismatch on round trip: {name}")
        new.replace(target)
    return len(hashes)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    print("Verified files:", package(a.root.resolve(),a.out.resolve()))
