"""Verify recovered ZIP bytes, BagIt SHA-1 manifests, and compute independent CSV SHA-256."""
import hashlib
import json
from pathlib import Path
import argparse
import zipfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--archives", type=Path, required=True)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
here = Path(__file__).resolve().parent
reference = here / "historical/identity-inputs/source-archive-digests.json"
expected = {v["dataset"]: v for v in json.loads((here / "verified-source-receipt.json").read_text())}
report = []
for entry in json.loads(reference.read_text())["reports"]:
    name = entry["title"]
    original = expected[name]
    archive_path = args.archives / original["archive"]
    with archive_path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != entry["archive_sha256"] or digest != original["sha256"]:
        raise ValueError(f"{name}: ZIP differs from the original archive digest")
    checks = {}
    with zipfile.ZipFile(archive_path) as az:
        manifests = [n for n in az.namelist() if Path(n).name in {'manifest-sha1.txt', 'tagmanifest-sha1.txt'}]
        if len(manifests) != 2:
            raise ValueError(f'{name}: expected BagIt payload and tag manifests')
        for manifest in manifests:
            for line in az.read(manifest).decode('utf8').splitlines():
                value, member = line.split(None,1)
                filename = str(Path(manifest).parent / member.strip().lstrip('*'))
                sha1, sha256 = hashlib.sha1(), hashlib.sha256()
                with az.open(filename) as f:
                    while data := f.read(1024*1024):
                        sha1.update(data)
                        sha256.update(data)
                if sha1.hexdigest() != value:
                    raise ValueError(f'{filename}: BagIt SHA-1 mismatch')
                checks[filename] = {'bytes':az.getinfo(filename).file_size, 'sha1':value, 'sha256':sha256.hexdigest()}
    if checks != original["verified_manifest_entries"]:
        raise ValueError(f"{name}: mismatch with the recovered entry digests")
    report.append(dict(dataset=name, source=original["source"], archive=archive_path.name,
                       bytes=archive_path.stat().st_size, sha256=digest,
                       matched_original_archive=True, verified_manifest_entries=checks))
    print("Verified", name, digest, flush=True)
args.out.write_text(json.dumps(report, indent=2) + "\n")
