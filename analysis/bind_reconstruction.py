"""Bind the reconstructed confirmation inputs and fits to their read-only historical evidence."""
import argparse
import hashlib
import json
from pathlib import Path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, observed {actual!r}")


def bind(data, replay, evidence):
    index = json.loads((evidence / "source-index.json").read_text())
    anchors = {item["path"]: item["sha256"] for item in index["model_unit_reports"]}
    name = "results/netflow_v2_confirmation_0063/confirmation_metrics.json"
    check(digest(evidence / name), anchors[name], name)
    report = json.loads((evidence / name).read_text())
    result = dict(description="Post-review reconstruction manifest, independent of the original manifests.",
                  original_confirmation_report_sha256=anchors[name],
                  original_manifest_digests={k: report[k] for k in (
                      "artifact_manifest_sha256", "confirmation_data_manifest_sha256")}, domains={})
    families = {"ordinary_ae": "pilot", "gc_fiw": "group_conserving_fiw", "hard_selection_ae": "feature_selection"}
    for domain in report["datasets"]:
        ds = domain["dataset_id"]
        base = data / ds
        folder = replay / ds
        inputs = [base / f"{ds}_selection.csv", base / f"{ds}_confirmation.csv.gz",
                  base / f"{ds}_grouped_roles.csv.gz", *sorted((base / "arrays").glob("*"))]
        inputs = {path.relative_to(base).as_posix(): digest(path) for path in inputs if path.is_file()}
        check(inputs[f"{ds}_confirmation.csv.gz"], domain["data_sha256"], ds)
        score = digest(folder / f"{ds}_historical_scores.npz")
        check(score, domain["scores_sha256"], f"{ds} scores")
        units = []
        for unit in domain["models"]:
            method, seed = unit["method"], unit["seed"]
            path = folder / f"seed_{seed}" / method
            receipt = json.loads((path / "fit-receipt.json").read_text())
            record = f"results/netflow_v2_{families[method]}/{ds}/seed_{seed}/metrics.json"
            check(digest(evidence / record), anchors[record], record)
            check(receipt["original_metrics_sha256"], anchors[record], record)
            check(receipt["thresholds"], unit["thresholds"], record)
            model_digest = digest(path / "model.pt")
            check(model_digest, receipt["model_sha256"], record)
            units.append(dict(method=method, seed=seed, original_metrics_path=record,
                              original_metrics_sha256=anchors[record], thresholds=unit["thresholds"],
                              reconstructed_checkpoint_sha256=model_digest,
                              config_sha256=json.loads((evidence / record).read_text())["config_sha256"]))
        check({(u["method"], u["seed"]) for u in units},
              {(m, s) for m in families for s in range(20260827, 20260832)}, ds)
        check(len(units), 15, ds)
        result["domains"][ds] = dict(rows=domain["rows"], inputs_sha256=inputs,
                                     original_score_bytes_sha256=score, model_units=units)
    check(set(result["domains"]), {"nf_ton_iot_v2", "nf_cse_cic_ids2018_v2"}, "domains")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("data", "replay", "evidence", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    manifest = bind(args.data, args.replay, args.evidence)
    args.out.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
