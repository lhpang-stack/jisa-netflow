# Input identity and post-review separation analysis

This supplement accompanies the NetFlow study. The four exploratory splits and the two confirmation samples were reconstructed from the same four NetFlow v2 source archives. All four archive digests, all four grouped-role compressed files, both confirmation selection CSVs and both confirmation compressed CSVs match their historical SHA-256 values. The four development roles in each domain also match 64 archived NPY file hashes in total. The reconstructed preprocessing objects were fitted on the 50,000 normal training records in each domain. We checked their column order, groups, shapes and unknown-category rates against frozen metadata. Reapplying each transform in batches produced the stored float32 model vectors for all 1,184,200 rows. The original manifest bytes have not been recovered. The new receipts document the reconstruction.

## File guide

| File or directory | Contents |
|---|---|
| `tables/replay-receipt.json` | Reconstruction checks and source coverage counts |
| `tables/pairwise-input-overlap.csv` | Each pair of roles, with counts of shared vectors and affected rows on both sides for each representation |
| `tables/evaluation-overlap.csv` | Test rows matched to any development role and confirmation rows matched to any exploratory role |
| `tables/encoding-coarsening.csv` | Counts after dropping DNS_QUERY_ID, encoding categorical variables, applying the numerical transform and converting to float32 |
| `tables/within-role-multiplicity.csv` | Number of distinct vectors, singletons, repeated vectors and affected rows by role and binary class |
| `tables/role-by-source-family.csv` | Record counts for every exploratory role and original attack name |
| `membership-sha256.json` | Ordered role memberships bound to source-row ordinal, historical pattern, binary label and attack or family name |
| Domain `summary.json` and `refined-overlap.json` | Full role-pair and within-role results, including multiplicity histograms |
| `historical-bounds/` | Feasible rates and method differences at the original frozen thresholds after filtering by input novelty |

The source-row ordinal starts at zero in each original CSV. The historical split grouped rows by a 64-bit hash of 41 portable fields. The post-review comparisons use exact equality of the complete row bytes for each specified representation, with signed numeric zeros treated as equal. Binary labels and family names do not enter the equality test. Counts for a binary stratum on one side of a role pair include every equality with the other role, irrespective of the label on that side. A repeated row contributes once to affected rows per occurrence. Shared distinct-vector counts have a different denominator. A row that matches several earlier roles is counted once in the union summary.

## Reconstruction sequence

Run the command-line drivers in `analysis/identity` with the frozen `fiwae` source on the Python path. The repository uses the tag `jisa-submission-candidate-20260901`. The README alongside the drivers gives the input layout and commands. For each domain, `replay_identity.py roles` binds the source ZIP to its historical digest and replays deterministic source selection and grouping. Its `arrays` stage refits the original transformer exclusively on the normal AE-training role. Its `confirmation` stage for CSE and ToN calls the historical sampling and materialisation functions under decision 0063 and verifies the selected-row digest before transforming confirmation inputs. A gzip header time is restored only if the resulting complete compressed file matches its historical digest.

Run `overlap_audit.py` for actual full and selected float32 inputs. Then run `refine_encoding.py` to resolve intermediate sources of equality, and `archive_multiplicity.py` on the two confirmation domains to count original normal records per sampled raw pattern. Use `audit_membership.py` and `assemble_identity.py` to regenerate the lightweight receipts and tables. The larger source flow archives, row matrices and score arrays can be regenerated locally.

## Post-review estimands

For the nominal-threshold novelty analysis, the model, threshold and candidate choice are frozen. The analysis changes only which evaluation rows contribute. When comparing methods with different inputs, the common retained set consists of rows novel in every compared representation. The resulting population may omit most of an attack family. The set can vary across seeds when hard selection retains different columns.

The original published confusion counts also bound results for a novel subset of known size. Suppose a class has N rows and k alerts, of which n rows remain after filtering. The number of retained alerts is between max(0,k−N+n) and min(k,n). Dividing by n gives the rate bounds. For two methods on the same retained rows, subtract opposite endpoints to bound their difference. These bounds express what is compatible with the original aggregate counts. The number of true positives and false positives on the retained rows, if available, gives the observed rates directly.

A further post-review analysis (`purified_eval.py`) recalibrates and reselects among original candidate configurations using newly fitted candidate checkpoints. In each candidate's actual representation, calibration excludes rows equal to either the AE-fitting or importance-fitting role. Validation excludes both fitting roles and the entire original calibration role. The seven candidates share the same validation comparison set. Selection uses nominal-1% recall, average precision and then the smaller parameter. The development decision is written before the test arrays are read. Evaluation reports coverage and metrics on each method's own eligible rows and the intersection for the three selected methods. All four development roles are excluded from exploratory tests. All six exploratory roles are excluded from confirmation. Small calibration and validation populations, lost families and differences from the original flow distribution affect interpretation. These checks leave the separation between the two fitting roles at their original split definition.
