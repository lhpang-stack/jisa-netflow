#!/bin/zsh
# Sequential, round-robin ordering gives an early complete pair in both domains.
set -euo pipefail
base=${0:A:h}
for inner in 20260827 20260828 20260829 20260830 20260831; do
  for domain in nf_cse_cic_ids2018_v2 nf_ton_iot_v2; do
    for outer in 20261125 20261126; do
      if [[ ! -f "$base/results/$outer/$domain/seed_$inner/complete.json" ]]; then
        zsh "$base/run_selected_unit.sh" "$domain" "$outer" "$inner"
      fi
    done
  done
done
