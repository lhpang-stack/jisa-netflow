# Reproducing the JISA revision

The submission evaluated three trained detection pipelines. The original confirmation froze the selected models and thresholds before scoring. The revision reconstructs those observations and adds experiments motivated by peer review. Results from the two periods are reported separately. Historical strings such as “preregistered” in immutable evidence refer to internal prespecification. We have no corresponding public registration.

## Recalculate the historical tables

Start in the directory containing this guide. Use a new working directory on a volume with room for four source archives, float32 matrices and checkpoints. Keep this directory separate from the evidence distribution. The commands below assume a POSIX shell.

```sh
R1=$(pwd)
WORK=$(mktemp -d)
python3 "$R1/supplement/build_evidence.py" "$R1/supplement/historical-evidence-inputs.tar.gz" "$WORK/tables"
diff -r "$R1/supplement/tables" "$WORK/tables"
```

This step requires Python 3.11 or later and only its standard library. The smaller archive contains 107 original metric and configuration files. The four-domain tables cover group widths and allocations, historical FIW, both false-positive cutoffs, family composition and the four interpretation audits.

## Install the numerical dependencies

Extract the working snapshot from the submission candidate. The separately supplied patches in `supplement/historical/executed-versions` each apply to this same snapshot. The source index binds every historical result to its recorded commit. Do not apply the patches in sequence.

```sh
mkdir -p "$WORK/source"
unzip -q "$R1/supplement/historical/candidate-source.zip" -d "$WORK/source"
python3.12 -m venv "$WORK/venv"
. "$WORK/venv/bin/activate"
python -m pip install -r "$R1/protocol/revision-environment.txt"
export PYTHONPATH="$WORK/source/src"
export MPLCONFIGDIR="$WORK/mpl"
```

The revision used Python 3.12.14 on macOS arm64 with all PyTorch computation on CPU. The snapshot's base project dependencies handle preprocessing, `model` installs PyTorch, `viz` installs matplotlib and seaborn, and `dev` supplies the test, coverage and lint tools. The pinned revision environment includes pytest. Exact numerical replay can depend on thread count, architecture, numerical libraries and their builds. The historical replay requests four Torch CPU threads. The matched-control and alternative-partition experiments use one. The targeted early-stopping sensitivity uses the original four-thread configuration to hold the update path fixed. Use paired comparisons from the same execution setting.

To verify the headline inflation estimates, run the following after NumPy is installed. It reconstructs the historical encoded weights from the archived group weights, records each group’s realized and intended mass, and checks all twelve printed domain medians against the dated audit.

```sh
python "$R1/analysis/recompute_floor_audit.py" --supplement "$R1/supplement" --out "$WORK/floor-audit.json"
diff "$WORK/floor-audit.json" "$R1/supplement/historical/recomputed-floor-audit.json"
```

## Restore memberships and exact model inputs

```sh
python "$R1/supplement/fetch_public_archives.py" --out "$WORK/archives"
python "$R1/supplement/verify_archives.py" --archives "$WORK/archives" --out "$WORK/archive-receipt.json"
```

For an archive already obtained from its authors, verify it in the same manner. The public records and file digests are listed in `supplement/verified-source-receipt.json`.

| Domain argument | Archive filename |
|---|---|
| nf_bot_iot_v2 | befb58edf3428167_MOHANAD_A4706.zip |
| nf_cse_cic_ids2018_v2 | b3427ed8ad063a09_MOHANAD_A4706.zip |
| nf_ton_iot_v2 | 9bafce9d380588c2_MOHANAD_A4706.zip |
| nf_unsw_nb15_v2 | fe6cb615d161452c_MOHANAD_A4706.zip |

For each row set DOMAIN and ARCHIVE to the entries above. ARCHIVE includes the path to the local file. For example:

```sh
DOMAIN=nf_ton_iot_v2
ARCHIVE="$WORK/archives/9bafce9d380588c2_MOHANAD_A4706.zip"
bash "$R1/analysis/reproduce_domain.sh" "$DOMAIN" "$ARCHIVE" "$WORK" "$WORK/source" inputs
```

This reconstructs the six original roles, fits preprocessing on the normal AE-training role, checks archived development array digests, compares input representations, and reconstructs the two historical confirmation samples where applicable. The input stage starts from an empty domain output directory. The individual steps can also be invoked from the identity drivers. Confirmation source-frequency counts are computed by streaming the original archive and matching only the represented source patterns.

## Reconstruct the historically selected fits

```sh
bash "$R1/analysis/reproduce_domain.sh" "$DOMAIN" "$ARCHIVE" "$WORK" "$WORK/source" historical
```

This stage uses archived selected hyperparameters, reconstructs selected checkpoints and compares both normal calibration cutoffs to their archived values. For CSE and ToN it evaluates all 15 selected models on the verified confirmation inputs and verifies the SHA-256 of the full score archive against the original record. For compatibility it also writes a pickle-free portable version with different string encoding. Readers can inspect the numeric score members of the byte-identical archive with NumPy's default `allow_pickle=False`. The diagnostic calculations use the archived score order, to which the selected source rows and labels are bound. The ROC comparisons do not feed a cutoff back into a detector. Summary figures and tables are written under the working directory.

After both confirmation domains finish, generate a binding of the actual local binary files:

```sh
python "$R1/analysis/bind_reconstruction.py" --data "$WORK/data" --replay "$WORK/replay" \
  --evidence "$R1/supplement/historical" --out "$WORK/reconstructed-confirmation-bindings.json"
```

The original model-artifact and confirmation-data manifests remain missing. Their historical digests are included in the new binding. The new checkpoint digests describe the files created during that execution. Exact accumulated scores can be verified independently of the serialization of a recreated checkpoint.

To repeat the score-blind capacity audit after preparing CSE and ToN, run:

```sh
python "$R1/analysis/replay_capacity.py" --data "$WORK/data" --config "$WORK/source/configs/netflow_v2_confirmation_family_closure_capacity.toml" \
  --table "$R1/supplement/historical/family_closure_capacity.md" --out "$WORK/recomputed-family-closure.json"
```

This checks each family row against the archived Markdown table. It reconstructs the scientific contents of the missing decision-0062 JSON. Its provenance fields belong to the revision.

## Fit the post-review comparisons

```sh
bash "$R1/analysis/reproduce_domain.sh" "$DOMAIN" "$ARCHIVE" "$WORK" "$WORK/source" controls
```

The fixed-partition comparison uses five paired seeds per domain, 15 arms and 43 candidate evaluations per seed. Three score-only candidates reuse the ordinary AE, giving 40 trained AEs. Each permutation and each random support has its own selection over three candidates. The five control assignments are averaged within seed, then compared within domain. The actual group count, encoded width and parameter count accompany hard selection. The checks rederive each selected candidate, verify the recorded score-only weights against the ordinary AE state, and check the group masses and hard supports of all 43 candidates. The original one-seed pilot of the revision driver is documented by `protocol/initial-driver.patch`.

The novelty analysis evaluates full-input methods on the same unexposed rows. For each hard comparison it intersects the unexposed rows under the two selected supports before scoring either method. It reports the retained rows by family for each pair. A separate run on the three primary arms excludes previously seen model inputs already at calibration and development, repeats the original threshold and candidate-selection rules, and evaluates the selected methods on their common retained population. These are distinct estimands.

After all four domains finish:

```sh
python "$R1/analysis/summarize_controls.py" "$WORK/controls" "$WORK/controls-summary.json"
```

The summary requires all 20 domain–seed cells. Two additional outer partitions per domain in CSE and ToN address sensitivity to resampling from the same exploratory pool. Their two alternative splits must be interpreted against the same-thread original-partition fits. The independent confirmation rows never participate in repartitioning, fitting or selection.

For an audit of the 7,500 held-out normal early-stopping records under the original supports, use the same historical data and group-map inputs:

```sh
python "$R1/analysis/inner_holdout.py" --data "$WORK/data" --group-map "$R1/supplement/tables/group_map.json" --out "$WORK/inner-holdout.csv"
```

For the alternative outer partitions, the scripts, the four partition receipts, their 20 fitting-unit records, and the tabular results accompany the analysis in `supplement/alternative-partitions`. Its README gives the commands for repartitioning, fitting, measuring input overlap and rerunning development selection. To reproduce the layout expected by those commands after following the steps above:

```sh
export JISA_VENV="$WORK/venv"
export JISA_IDENTITY="$WORK/identity-workflow"
export JISA_CONTROLS="$R1/analysis/allocation_controls.py"
mkdir -p "$JISA_IDENTITY"
ln -s "$WORK/source/src" "$JISA_IDENTITY/src"
ln -s "$WORK/source/configs" "$JISA_IDENTITY/configs"
ln -s "$WORK/data" "$JISA_IDENTITY/data"
cp "$R1"/analysis/identity/*.py "$JISA_IDENTITY/"
```

Run the partition drivers from a fresh working copy of their scripts so generated matrices, scores and checkpoints stay outside the supplementary archive. After obtaining all 20 fixed-partition control runs, the independent export verifies 860 candidate records and stores model- and family-level summaries:

```sh
python "$R1/analysis/export_controls.py" --runs "$WORK/controls" --data "$WORK/data" --out "$WORK/matched-controls"
python "$R1/analysis/identity/export_purified.py" --arrays "$WORK/data" --runs "$WORK/controls" --results "$WORK/purified" --output "$WORK/purified-primary" --require-cells 20
```

To regenerate the source-based reconstruction tests:

```sh
PYTHONPATH="$WORK/source/src:$R1/analysis/identity:$R1/analysis/confirmation-diagnostics:$R1/supplement/alternative-partitions" \
  python -m pytest -q "$R1"/analysis/identity/test_*.py "$R1/analysis/confirmation-diagnostics/test_score_diagnostics.py" "$R1/supplement/alternative-partitions/test_sensitivity.py"
```

The inner-holdout sensitivity conditions on the originally selected hyperparameters. Its eligibility rule includes every historical hard support with at least half the normal holdout vectors seen in the optimizer sample. See the dated internal protocol. The analysis preserves each original optimizer row and its order, excludes repeats from the epoch-selection holdout, refits the originally selected model, recalibrates using the original normal calibration role and then evaluates the balanced test. Run after the historical replay:

```sh
python "$R1/analysis/holdout_sensitivity.py" --counts "$WORK/inner-holdout.csv" --history "$R1/supplement/historical/results" --configs "$WORK/source/configs" --data "$WORK/data" --replay "$WORK/replay" --out "$WORK/holdout-refits"
```

## Rebuild figures and tables

The first two figures are programmatically drawn schematics. The family heatmap reads the frozen model-level confirmation metrics. To rebuild the new ToN distribution and ROC figure from its score inputs, run the historical replay for ToN as above. The plotting code builds the figure from the per-seed diagnostic files generated there.

```sh
mkdir -p "$WORK/figures" "$WORK/display-tables"
python "$R1/analysis/plot_schematics.py" "$WORK/figures"
python "$R1/analysis/plot_frozen_results.py" "$R1/supplement/historical/results/netflow_v2_confirmation_0063/confirmation_metrics.json" "$WORK/figures"
python "$R1/analysis/render_overlap_table.py" "$R1/supplement/identity" "$WORK/display-tables/overlap.tex"
python "$R1/analysis/render_control_table.py" "$R1/supplement/matched-controls/paired-contrasts.json" "$WORK/display-tables/controls.tex"
python "$R1/analysis/render_partitions_table.py" "$R1/supplement/alternative-partitions/tables/main_readout.json" "$R1/supplement/matched-controls/selected-units.csv" "$WORK/display-tables/partitions.tex"
```

The supplementary evidence archive also supplies the aggregate plot inputs directly. From the activated environment, the following command regenerates the ToN tail/ROC plot without repeating the model fits.

~~~sh
python "$R1/analysis/confirmation-diagnostics/plot_confirmation.py" --domain "$R1/supplement/confirmation-diagnostics/nf_ton_iot_v2" --label ToN-IoT --seeds 20260827 20260828 20260829 20260830 20260831 --out "$WORK/ton-figure"
~~~

To reconstruct the additional fixed-budget and common-input contrasts, export the controls as above, copy the post-review outputs from $WORK/novelty to `control-novelty` alongside the `matched-controls` directory, and run `python "$R1/analysis/compare_budgets.py" "$WORK"`. The published contrasts are in `supplement/matched-controls/additional-contrasts.json`.

The matched ROC diagnostic verifies the selected score and label digests before finding attainable points on the balanced and natural test sets. To reproduce S6–S8, run:

~~~sh
python "$R1/analysis/compare_at_common_fpr.py" --runs "$WORK/controls" --data "$WORK/data" --out "$WORK/matched-controls"
python "$R1/analysis/render_comparison_supplement.py" "$R1/supplement" > "$WORK/comparison-tables.md"
diff "$WORK/comparison-tables.md" "$R1/supplement/comparison-tables.md"
~~~

To repeat the independent score-to-endpoint check on all post-review fixed-partition arms, including unselected fixed-K hard budgets:

~~~sh
python "$R1/analysis/check_control_endpoints.py" --runs "$WORK/controls" --data "$WORK/data" --out "$WORK/control-endpoints.json"
diff "$R1/supplement/verification/control-endpoints.json" "$WORK/control-endpoints.json"
~~~
