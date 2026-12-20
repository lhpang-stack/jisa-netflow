"""Verify all fixed-partition controls and export only aggregate evidence for the supplement."""
import argparse
import csv
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from summarize_controls import DOMAINS, SEEDS, summarize
from verify_controls import verify


def dump_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def dump_csv(path, rows):
    if not rows:
        raise ValueError(f"No observations for {path}")
    with path.open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build(runs, data, out):
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        raise FileExistsError(out)
    summary = summarize(runs)
    with TemporaryDirectory(dir=out.parent) as work:
        stage = Path(work) / "export"
        stage.mkdir()
        receipts, family_results = [], []
        for ds in DOMAINS:
            for seed in SEEDS:
                relative = Path(ds) / f"seed_{seed}"
                src = runs / relative
                dest = stage / "units" / relative
                dest.mkdir(parents=True)
                receipts.append(verify(src, data/ds/"arrays"))
                for path in sorted(src.rglob("*.json")):
                    target = dest / path.relative_to(src)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    copyfile(path, target)
                selected = json.loads((src/"selected.json").read_text())
                for arm, value in selected.items():
                    for role in ["test_balanced", "test_natural"]:
                        result=json.loads((src/arm/f"{role}_{value:.2f}.json").read_text())
                        for family, vals in result["families_1pct"].items():
                            family_results.append(dict(dataset=ds, seed=seed, arm=arm, role=role, family=family, **vals))
        dump_json(stage/"verification.json", receipts)
        dump_json(stage/"paired-contrasts.json", summary["paired_contrasts"])
        dump_csv(stage/"selected-units.csv", summary["selected_method_units"])
        dump_csv(stage/"matched-k.csv", summary["hard_matched_k"])
        dump_csv(stage/"family-recalls.csv", family_results)
        stage.rename(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("runs", "data", "out"):
        p.add_argument("--"+key,type=Path,required=True)
    args=p.parse_args()
    build(args.runs, args.data, args.out)
