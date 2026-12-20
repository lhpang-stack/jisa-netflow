"""Recompute the source-only family-closure capacity checks and compare their entire published table."""
import argparse
import difflib
import json
from pathlib import Path
from fiwae.confirmation_family_closure_capacity import (
    audit_dataset_family_closure_capacity, load_family_closure_capacity_config, render_markdown)
from fiwae.provenance import sha256


def run(args):
    config=load_family_closure_capacity_config(args.config)
    datasets=[]
    for spec in config.datasets:
        ds=spec.dataset_id
        base=args.data/ds
        source=json.loads((base/"source-report.json").read_text())
        if sha256(Path(source["archive"]))!=source["archive_sha256"]:
            raise ValueError(f"Source digest mismatch: {ds}")
        result=audit_dataset_family_closure_capacity(
            source,base/f"{ds}_grouped_roles.csv.gz",base/f"{ds}_grouping.json",
            mapping=spec.mapping,chunk_size=config.chunk_size,pattern_cap_per_family=config.pattern_cap_per_family)
        datasets.append(result)
    record=dict(purpose="Post-review recomputation of decision 0062", datasets=datasets,
                config_sha256=sha256(args.config), archived_table_sha256=sha256(args.table))
    actual = render_markdown(record).rstrip("\n").splitlines()
    expected = args.table.read_text().rstrip("\n").splitlines()
    if actual != expected:
        print("\n".join(difflib.unified_diff(expected, actual)), flush=True)
        raise ValueError("Reconstructed family closure table differs from original")
    record["all_historical_table_rows_match"]=True
    args.out.write_text(json.dumps(record,indent=2,ensure_ascii=False)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ["data","config","table","out"]:
        parser.add_argument("--"+k,required=True,type=Path)
    run(parser.parse_args())
