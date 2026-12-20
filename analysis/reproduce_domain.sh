#!/usr/bin/env bash
# Run in a fresh output directory with the exact revision Python environment active.
set -eu
if [ "$#" -ne 5 ]; then
  echo "Usage: bash reproduce_domain.sh DOMAIN SOURCE_ZIP OUTPUT_ROOT SNAPSHOT_DIR STAGE" >&2
  exit 2
fi
domain=$1
archive=$2
work=$3
snapshot=$4
stage=$5
analysis=$(cd "$(dirname "$0")" && pwd)
evidence="$analysis/../supplement/historical"
export PYTHONPATH="$snapshot/src"
configs="$snapshot/configs"
base="$work/data/$domain"
replay="$work/replay"
runs="$work/controls"
seeds="20260827 20260828 20260829 20260830 20260831"
identity="$analysis/identity"
diag="$analysis/confirmation-diagnostics"
case "$domain" in
  nf_cse_cic_ids2018_v2|nf_ton_iot_v2) confirmation=yes ;;
  nf_bot_iot_v2|nf_unsw_nb15_v2) confirmation=no ;;
  *) echo "Unknown domain" >&2; exit 2 ;;
esac
mkdir -p "$work"
case "$stage" in
  inputs)
    stages="roles arrays"
    if [ "$confirmation" = yes ]; then stages="$stages confirmation"; fi
    for part in $stages; do
      python "$identity/replay_identity.py" "$part" --dataset "$domain" --archive "$archive" \
        --work "$work/data" --configs "$configs" --evidence "$evidence/identity-inputs"
    done
    python "$identity/overlap_audit.py" --dataset "$domain" --domain-dir "$base" \
      --evidence "$evidence/identity-inputs" --output "$base/input-overlap"
    python "$identity/refine_encoding.py" --domain-dir "$base" --output "$base/refined-overlap.json"
    if [ "$confirmation" = yes ]; then
      python "$identity/archive_multiplicity.py" --dataset "$domain" --domain-dir "$base" --output "$base/source-frequency"
    fi
    ;;
  historical)
    for seed in $seeds; do
      python "$analysis/replay_selected.py" fit --seed "$seed" --domain "$domain" --configs "$configs" \
        --data "$work/data" --history "$evidence/results" --out "$replay"
    done
    roles="threshold_calibration test_balanced test_natural"
    if [ "$confirmation" = yes ]; then
      python "$analysis/replay_selected.py" pack --domain "$domain" --configs "$configs" \
        --data "$work/data" --history "$evidence/results" --out "$replay"
      roles="$roles confirmation"
    fi
    python "$diag/replay_diagnostics.py" --data "$base" --history "$evidence/results" --replay "$replay" \
      --out "$work/diagnostics" --seeds $seeds --roles $roles
    for role in $roles; do
      [ "$role" = threshold_calibration ] && continue
      python "$diag/aggregate.py" --domain "$work/diagnostics/$domain" --role "$role" \
        --seeds $seeds --out "$work/tables/$domain/$role-summary.json"
    done
    if [ "$confirmation" = yes ]; then
      python "$diag/plot_confirmation.py" --domain "$work/diagnostics/$domain" --label "$domain" \
        --seeds $seeds --out "$work/tables/$domain"
      python "$diag/transfer_uncertainty.py" --npz "$replay/$domain/${domain}_historical_scores.npz" \
        --metrics "$evidence/results/netflow_v2_confirmation_0063/confirmation_metrics.json" \
        --data "$base" --out "$work/tables/$domain/frequency-uncertainty.json"
    fi
    ;;
  controls)
    for seed in $seeds; do
      python "$analysis/allocation_controls.py" --seed "$seed" --domain "$domain" --data "$base/arrays" \
        --out "$runs" --soft-config "$configs/netflow_v2_group_conserving_fiw.toml" \
        --hard-config "$configs/netflow_v2_feature_selection.toml"
      unit="$runs/$domain/seed_$seed"
      python "$analysis/verify_controls.py" --unit "$unit" --arrays "$base/arrays"
      python "$analysis/novelty_controls.py" --unit "$unit" --arrays "$base/arrays" \
        --out "$work/novelty/$domain/seed_$seed.json"
      python "$identity/purified_eval.py" --arrays "$base/arrays" --run "$unit" \
        --output "$work/purified/$domain/seed_$seed" --config "$configs/netflow_v2_group_conserving_fiw.toml"
    done
    ;;
  *) echo "Stage must be inputs, historical or controls" >&2; exit 2 ;;
esac
