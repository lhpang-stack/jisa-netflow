#!/bin/zsh
set -euo pipefail
: "${JISA_VENV:?Set to the revision Python environment}"
: "${JISA_IDENTITY:?Set to the directory with reconstructed exploratory roles and frozen source}"
: "${JISA_CONTROLS:?Set to allocation_controls.py}"
base=${0:A:h}
domain=$1
outer=$2
export PYTHONPATH="$JISA_IDENTITY/src"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
py="$JISA_VENV/bin/python"
if [[ ! -f "$base/partitions/$outer/$domain/partition.json" ]]; then
  "$py" "$base/prepare_partition.py" --config "$JISA_IDENTITY/configs/netflow_v2_preprocessing.toml" --source "$JISA_IDENTITY/data" --out "$base/partitions" --outer-seed "$outer" --domain "$domain"
fi
for inner in 20260827 20260828 20260829 20260830 20260831; do
  zsh "$base/run_selected_unit.sh" "$domain" "$outer" "$inner"
done
