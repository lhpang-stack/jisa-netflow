#!/bin/zsh
set -euo pipefail
: "${JISA_VENV:?}"
: "${JISA_IDENTITY:?}"
export PYTHONPATH="$JISA_IDENTITY/src:$JISA_IDENTITY"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
base=${0:A:h}
for complete in "$base"/results/*/*/seed_*/complete.json(N); do
  seed=${complete:h:t}
  domain=${complete:h:h:t}
  outer=${complete:h:h:h:t}
  p="$base/partitions/$outer/$domain"
  if [[ ! -f "$p/overlap/${seed}_hard.json" ]]; then
    "$JISA_VENV/bin/python" "$base/partition_overlap.py" --partition "$p" --result "${complete:h}" --representation hard
  fi
done
