#!/bin/zsh
set -euo pipefail
: "${JISA_VENV:?}"
: "${JISA_IDENTITY:?}"
: "${JISA_CONTROLS:?}"
base=${0:A:h}
domain=$1; outer=$2; inner=$3
export PYTHONPATH="$JISA_IDENTITY/src"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 LOKY_MAX_CPU_COUNT=1
"$JISA_VENV/bin/python" "$JISA_CONTROLS" --domain "$domain" --data "$base/partitions/$outer/$domain/arrays" --out "$base/results/$outer" --seed "$inner" --threads 1 --primary-only --soft-config "$JISA_IDENTITY/configs/netflow_v2_group_conserving_fiw.toml" --hard-config "$JISA_IDENTITY/configs/netflow_v2_feature_selection.toml"
