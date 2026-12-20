#!/bin/zsh
set -euo pipefail
: "${JISA_VENV:?}"
: "${JISA_IDENTITY:?}"
export PYTHONPATH="$JISA_IDENTITY/src:$JISA_IDENTITY"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
base=${0:A:h}
for domain in nf_ton_iot_v2 nf_cse_cic_ids2018_v2; do
  for outer in 20261125 20261126; do
    p="$base/partitions/$outer/$domain"
    for rep in full raw; do
      "$JISA_VENV/bin/python" "$base/partition_overlap.py" --partition "$p" --representation "$rep"
    done
  done
done
