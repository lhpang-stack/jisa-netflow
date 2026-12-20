"""Recompute additional descriptive tables from the frozen, model-level JSON archive."""

import argparse
import hashlib
import json
import math
import tomllib
import tarfile
from pathlib import Path

ARCHIVE_SHA = "a6f49e3d108e51766ce6cbece90cea1220e1ed003e9e3a19d8f7e712babc97e0"
SUBSET_SHA = "e015d97aba80619717d0410eaed3487447b2574e552f7e89b8e93823fe539d66"
CONFIRM_SHA = "ff8b9c857186ae2fc77d85c57d5a4ab4c79e3436a30740f1550f2a3fc680d342"
ARMS = {"ordinary_ae": "pilot", "gc_fiw": "group_conserving_fiw",
        "hard_selection_ae": "feature_selection", "historical_fiw": "fiw_pilot"}
DOMAINS = ["nf_bot_iot_v2", "nf_cse_cic_ids2018_v2", "nf_ton_iot_v2", "nf_unsw_nb15_v2"]
SEEDS = tuple(range(20260827, 20260832))
POINTS = {"fixed_fpr_1pct": 0.01, "fixed_fpr_5pct": 0.05}

def partition(weights, widths, strength):
    total_weight = sum(weights.values())
    total_width = sum(widths.values())
    rows = {}
    for group, width in widths.items():
        ordinary = (1 - strength) * width / total_width
        importance = strength * weights[group] / total_weight
        share = ordinary + importance
        rows[group] = dict(columns=width, floored_weight=weights[group], width_term=ordinary,
                           importance_term=importance, share=share, fraction_due_to_importance=importance / share)
    assert math.isclose(sum(row["share"] for row in rows.values()), 1)
    return rows

def threshold_row(dataset, method, seed, role, point, metric):
    fp, tn = metric["false_positive"], metric["true_negative"]
    tp, fn = metric["true_positive"], metric["false_negative"]
    assert math.isclose(fp / (fp+tn), metric["false_positive_rate"])
    assert math.isclose(tp / (tp+fn), metric["recall"])
    return dict(dataset=dataset, method=method, seed=seed, role=role, nominal=POINTS[point],
                threshold=metric["threshold"], false_positives=fp, normals=fp+tn, detected_attacks=tp,
                attacks=tp+fn, observed_fpr=metric["false_positive_rate"], recall=metric["recall"])

def summarize_unit(ordinary, gc, hard):
    widths = {g:len(idx) for g,idx in ordinary["preprocessing"]["encoded_feature_groups"].items() if idx}
    weights = gc["semantic_feature_weights"]
    assert math.isclose(gc["semantic_weight_floor"], 0.05)
    assert weights.keys() == widths.keys()
    groups = partition(weights, widths, gc["selected_strength"])
    k = math.ceil(len(groups) / 4)
    support = hard["selected_semantic_features"]
    hard_rank = sorted(hard["semantic_feature_weights"], key=lambda g:(-hard["semantic_feature_weights"][g],g))
    assert hard_rank[:len(support)] == support
    assert len(support) == math.ceil(hard["selected_retention_fraction"] * len(groups))
    assert len(hard["selected_encoded_indices"]) == hard["model"]["input_dim"] == sum(widths[g] for g in support)
    p = sorted((q / sum(weights.values()) for q in weights.values()), reverse=True)
    deltas = {}
    for floor in [0.1, 0.2]:
        altered = partition({g:max(q,floor) for g,q in weights.items()},widths,gc["selected_strength"])
        deltas[str(floor)] = sum(abs(groups[g]["share"] - altered[g]["share"]) for g in groups) / 2
    unit = dict(dataset=gc["dataset_id"],seed=gc["seed"],groups=len(groups),encoded_width=sum(widths.values()),
                lambda_selected=gc["selected_strength"],top_quarter_count=k,top_quarter_floored_mass=sum(p[:k]),
                effective_groups=1 / sum(q*q for q in p),floor_count=sum(q == 0.05 for q in weights.values()),
                share_total_variation_at_higher_floor=deltas,
                hard_count=len(support),hard_width=hard["model"]["input_dim"],
                hard_parameters=hard["model"]["parameter_count"],
                full_parameters=ordinary["model"]["parameter_count"],
                hard_minus_gc_at_nominal_one_percent=hard["evaluation"]["test_balanced"]["fixed_fpr_1pct"]["recall"]
                - gc["evaluation"]["test_balanced"]["fixed_fpr_1pct"]["recall"])
    return dict(**unit,per_group=groups,hard_support=support)

def main(archive, out):
    assert hashlib.sha256(archive.read_bytes()).hexdigest() in (ARCHIVE_SHA, SUBSET_SHA)
    units, thresholds, pauc, inputs = [], [], [], {}
    with tarfile.open(archive) as source:
        def read(path):
            with source.extractfile(path) as f:
                buf = f.read()
            inputs[path] = hashlib.sha256(buf).hexdigest()
            return json.loads(buf)
        proto = "results/netflow_v2_domain_applicability/resolved_config.toml"
        with source.extractfile(proto) as entry:
            raw = entry.read()
            inputs[proto] = hashlib.sha256(raw).hexdigest()
            taxonomy = tomllib.loads(raw.decode())
        family_counts = read("results/netflow_v2_domain_applicability/metrics.json")["family_counts"]
        composition, group_map = {}, {}
        for domain in DOMAINS:
            role_info=read(f"results/netflow_v2_direction_cache/{domain}/manifest.json")["roles"]
            grouped={}
            observed=family_counts[domain]
            for family, labels in taxonomy["attack_families"][domain].items():
                grouped[family] = dict(raw_labels=labels, **observed[family])
            remaining = {role:role_info[role]["attack_rows"]-sum(v[role] for v in grouped.values())
                         for role in ("feature_weight","validation")}
            if any(remaining.values()):
                grouped["other_archive_labels"]=dict(raw_labels=taxonomy["excluded_attacks"][domain],**remaining)
            val = read(f"results/netflow_v2_importance_order_bridge/{domain}/metrics.json")["family_counts"]
            assert sum(val.values()) == role_info["validation"]["attack_rows"] == 15000
            for family in grouped.values():
                assert sum(val[l] for l in family["raw_labels"]) == family["validation"]
            composition[domain] = dict(
                validation_raw_label_counts=val, labeled_role_family_counts=grouped,
                role_binary_counts={r:{k:v[k] for k in ["rows","normal_rows","attack_rows"]} for r,v in role_info.items()},
                input_array_sha256={r:v["source_sha256"] for r,v in role_info.items()})
            for seed in SEEDS:
                data = {name:read(f"results/netflow_v2_{arm}/{domain}/seed_{seed}/metrics.json")
                        for name,arm in ARMS.items()}
                units.append(summarize_unit(data["ordinary_ae"], data["gc_fiw"], data["hard_selection_ae"]))
                if seed == SEEDS[0]:
                    prep=data["ordinary_ae"]["preprocessing"]
                    group_map[domain] = dict(columns=prep["encoded_feature_names"],
                                             encoded_feature_groups=prep["encoded_feature_groups"],
                                             unknown_category_rates=prep["unknown_category_rates"],
                                             excluded=prep["excluded_columns"])
                for method, run in data.items():
                    for role, metrics in run["evaluation"].items():
                        for p in POINTS:
                            thresholds.append(threshold_row(domain,method,seed,role,p,metrics[p]))
        loc = "results/netflow_v2_confirmation_0063/confirmation_metrics.json"
        conf = read(loc)
        assert inputs[loc] == CONFIRM_SHA
        for dataset in conf["datasets"]:
            for unit in dataset["models"]:
                domain, method, seed = dataset["dataset_id"],unit["method"],unit["seed"]
                for p in POINTS:
                    m = unit["metrics"]["threshold_metrics"][p]
                    old = [x for x in thresholds if (x["dataset"], x["method"], x["seed"], x["role"], x["nominal"])
                           == (domain, method, seed, "test_balanced", POINTS[p])]
                    assert len(old) == 1 and old[0]["threshold"] == unit["thresholds"][p] == m["threshold"]
                    thresholds.append(threshold_row(domain,method,seed,"confirmation",p,m))
                pauc.append(dict(dataset=domain,method=method,seed=seed,
                                 standardized_pauc_0_01=unit["metrics"]["standardized_pauc_0_01"]))
        audits = {}
        for key in ["importance_order_bridge","importance_metric_premise","spectral_capacity_premise","semantic_conditional_premise"]:
            doc = read(f"results/netflow_v2_{key}/metrics.json")
            assert doc["official_test_loaded"] is False
            audits[key] = dict(git_commit=doc["git_commit"],config_sha256=doc["config_sha256"],
                               roles=doc["loaded_roles"],domains={},
                               promotion_domains_passing=doc["summary"]["supported_promotion_domain_count"])
            for row in doc["summary"]["domains"]:
                name=row["dataset_id"]
                d=read(f"results/netflow_v2_{key}/{name}/metrics.json")
                if key=="importance_order_bridge":
                    fields=dict(concordance=d["concordance"],ci=d["concordance_interval"],
                                raw_p=d["permutation"]["p_value"],adjusted_p=row["holm_adjusted_p_value"],
                                passing_seeds=d["passing_seed_count"],positive_coverage=d["positive_coverage"],
                                graph={k:d["graph"][k] for k in ("candidate_edge_count","edge_count","node_count","minimum_edges","minimum_nodes")},
                                gates=row["gates"])
                elif key=="importance_metric_premise":
                    fields=dict(aggregate=d["aggregate"],gates=d["gates"])
                elif key=="spectral_capacity_premise":
                    fields=dict(effects=d["effects"],permutation_p=d["attribution"]["random_permutation_p_value"],gates=d["gates"])
                else:
                    fields=dict(normal=d["premise_one"],conditional=d["premise_two"], 
                                attribution={k:v for k,v in d["premise_three"].items() if k!="random_sets"},gates=d["gates"])
                audits[key]["domains"][name]=fields
    out.mkdir(exist_ok=True,parents=True)
    assert len(units)==20 and len(thresholds)==540 and len(pauc)==30
    for name, rows in (("allocation", units),("operating_points",thresholds),("confirmation_pauc",pauc),
                       ("interpretation_audits",audits),("role_composition",composition),("group_map",group_map),("input_sha256",inputs)):
        (out/(name+".json")).write_text(json.dumps(rows,indent=2,allow_nan=False)+"\n")

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    main(args.archive,args.output)
