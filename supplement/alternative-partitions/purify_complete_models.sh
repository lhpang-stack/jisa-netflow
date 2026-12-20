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
  out="$base/purified/$outer/$domain/$seed"
  if [[ ! -f "$out/purified-results.json" ]]; then
    "$JISA_VENV/bin/python" "$JISA_IDENTITY/purified_eval.py" --arrays "$p/arrays" --run "${complete:h}" --output "$out" --config "$JISA_IDENTITY/configs/netflow_v2_group_conserving_fiw.toml" --threads 1
  fi
done
