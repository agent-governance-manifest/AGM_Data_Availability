# AGM JSS submission replication package

Intended release tag: `jss-submission-v1.0`

This package contains the finalized repository audit tables, de-identified evaluation summaries, and offline lifecycle benchmarks for the JSS submission. The authoritative 50-repository table has SHA-256 `d32848fcf8f4ebffdb077c5ab52bed2032139dbd711b38d70494d0706e23342f`.

## Run offline

With Python 3.11 or later, run `python -B verify_public_release.py` to check all published files. Install `PyYAML==6.0.2` from `benchmark_b_plus/requirements.txt` before disconnecting. Obtain a local code repository with all five objects below and check it out at `6939a66`. The engine is read by Git object ID. From this data repository root, replacing `../agm-code` with the code repository location, run:

```sh
python -B benchmark_b_plus/run_benchmark.py --dataset regression_30 --source ../agm-code --output ../jss-run-regression
python -B benchmark_b_plus/run_benchmark.py --dataset holdout_8 --source ../agm-code --output ../jss-run-holdout
python -B benchmark_b_plus/sensitivity_b3_cov/run_sensitivity.py --source ../agm-code
```

Compare the two generated `benchmark_round_functional.json` and `benchmark_metrics_functional.json` files against the published files. Wall-clock timings depend on the host. The sensitivity script uses locked input and writes only in its sensitivity directory. Archived PR metadata supports replay without GitHub requests. The historical isolation audit describes the authoring workspace. The portable SHA verifier works directly on the released package.

## Directory map

| Location | Contents |
| --- | --- |
| `data/` | 50-repository authoritative table, 15-repository pre-adjudication reliability, 20 adjudications, 35-repository harmonization, v0.1.0 aggregate outcomes, TE01–TE16, formative codes and event counts |
| `benchmark_b_plus/` | Frozen inputs, source audit, regression and holdout methodology, lock manifests, historical runs, and offline harness |
| `benchmark_b_plus/strict_five_arm/` | Strict five-arm 30-trajectory regression results |
| `benchmark_b_plus/holdout_8/` | Six public PR histories and two constructed trajectories with independent truth and results |
| `benchmark_b_plus/sensitivity_b3_cov/` | Coverage and inventory sensitivity variants, matrix and residual trace |
| `AGM_Bplus_evidence_breakdown.csv` | Evidence-type breakdown for Supplementary Table S29 |
| `scripts/` | Figure and manuscript gate scripts |
| `figures/fig_governance_gap.pdf`, `manuscript/elsarticle.cls`, `manuscript/elsarticle-num.bst` | Final aggregate figure and stock typesetting assets used by the gate self-test |

To regenerate the governance plot after installing matplotlib and Pillow, run `python -c "from scripts.plot_jss_figures import governance_gap; governance_gap()"`. The PR UI figure routine consumes the article's source captures outside this package. Run `python -B scripts/check_jss_gates.py --self-test` for the standalone gate self-test.

Outcome summaries use the denominators printed in each table. The anonymized formative records use pseudonymous participant keys and coded fields. The benchmark CSV includes the shared adjacent 2×2 cohort, and the reports explain the separate evidence-generation metric and historical resurrection unit.

## Code versions

| Tag | Exact Git commit | Use |
| --- | --- | --- |
| `jss-v0.1.0` | `c781a2f40d823ca8b5cc53fb43ccf2c4f88dfa1b` | Early reviewer and contributor evaluations |
| `jss-vnext-core` | `baf711cfb4a8b5bf943f739a6eaf9707551dc914` | TE01–TE16 reference |
| `jss-phase2.1.3` | `6939a6602652acc1493658e0fc93125824df7cb0` | Iteration 3 and frozen benchmark comparison |
| `jss-en-ui-render` | `1314e0e56f65882147f078f672362f039951e2f4` | English presentation snapshot |
| `jss-vnext-hardened` | `f237a7d94b730c9893a67ff36244b0cec04eb3ce` | Strict benchmarks and retention sensitivity |

Public PR metadata is traceable to the repositories and PR numbers named in the trajectory files. Cite this repository, the release tag, and the exact code version when reusing results. [Code repository](https://github.com/agent-governance-manifest/agent-governance-manifest)
