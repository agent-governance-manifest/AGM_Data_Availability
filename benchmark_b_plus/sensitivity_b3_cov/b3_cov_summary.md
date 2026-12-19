# B3 coverage sensitivity

Values are proportions. ‘—’ means no denominator. History is counted per evidence record × later round.

Two variants execute the exact locked service, with only the B3 retention predicate replaced in memory. The coverage footprint is each current compiled obligation scope, the cumulative inventory for summary/inventory, and the executable fixture inputs for test command and artifact. The inventory variant overrides only O-CHANGED-FILES. The algorithm never reads truth labels. B3 and Hardened observations are taken from the locked runs.

## Same-cohort comparison

| Dataset / subset | Arm | Total = safe + invalid | TP / FN / FP / TN | Recall / Precision / FPR | Generation precision | History | Signoff wrong / unnecessary |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| regression_30 / all | B3 | 379 = 147 + 232 | 118 / 29 / 67 / 165 | 80.27% / 63.78% / 28.88% | 63.24% | 0 | 0.00% / 0.00% |
| regression_30 / all | B3+cov | 379 = 147 + 232 | 117 / 30 / 0 / 232 | 79.59% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |
| regression_30 / all | B3+cov+inv | 379 = 147 + 232 | 147 / 0 / 0 / 232 | 100.00% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |
| regression_30 / all | AGM-Hardened | 379 = 147 + 232 | 144 / 3 / 0 / 232 | 97.96% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |
| regression_30 / synthetic_12 | B3 | 174 = 69 + 105 | 55 / 14 / 25 / 80 | 79.71% / 68.75% / 23.81% | 67.50% | 0 | 0.00% / 0.00% |
| regression_30 / synthetic_12 | B3+cov | 174 = 69 + 105 | 54 / 15 / 0 / 105 | 78.26% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |
| regression_30 / synthetic_12 | B3+cov+inv | 174 = 69 + 105 | 69 / 0 / 0 / 105 | 100.00% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |
| regression_30 / synthetic_12 | AGM-Hardened | 174 = 69 + 105 | 66 / 3 / 0 / 105 | 95.65% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |
| regression_30 / real_pr_18 | B3 | 205 = 78 + 127 | 63 / 15 / 42 / 85 | 80.77% / 60.00% / 33.07% | 60.00% | 0 | 0.00% / 0.00% |
| regression_30 / real_pr_18 | B3+cov | 205 = 78 + 127 | 63 / 15 / 0 / 127 | 80.77% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |
| regression_30 / real_pr_18 | B3+cov+inv | 205 = 78 + 127 | 78 / 0 / 0 / 127 | 100.00% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |
| regression_30 / real_pr_18 | AGM-Hardened | 205 = 78 + 127 | 78 / 0 / 0 / 127 | 100.00% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |
| holdout_8 / all | B3 | 105 = 34 + 71 | 27 / 7 / 17 / 54 | 79.41% / 61.36% / 23.94% | 50.00% | 0 | 0.00% / 0.00% |
| holdout_8 / all | B3+cov | 105 = 34 + 71 | 27 / 7 / 1 / 70 | 79.41% / 96.43% / 1.41% | 92.86% | 0 | 0.00% / 0.00% |
| holdout_8 / all | B3+cov+inv | 105 = 34 + 71 | 34 / 0 / 1 / 70 | 100.00% / 97.14% / 1.41% | 94.29% | 0 | 0.00% / 0.00% |
| holdout_8 / all | AGM-Hardened | 105 = 34 + 71 | 34 / 0 / 1 / 70 | 100.00% / 97.14% / 1.41% | 94.29% | 0 | 0.00% / 0.00% |
| holdout_8 / holdout_synthetic_2 | B3 | 32 = 12 + 20 | 11 / 1 / 7 / 13 | 91.67% / 61.11% / 35.00% | 33.33% | 0 | — / 0.00% |
| holdout_8 / holdout_synthetic_2 | B3+cov | 32 = 12 + 20 | 11 / 1 / 1 / 19 | 91.67% / 91.67% / 5.00% | 83.33% | 0 | — / 0.00% |
| holdout_8 / holdout_synthetic_2 | B3+cov+inv | 32 = 12 + 20 | 12 / 0 / 1 / 19 | 100.00% / 92.31% / 5.00% | 84.62% | 0 | — / 0.00% |
| holdout_8 / holdout_synthetic_2 | AGM-Hardened | 32 = 12 + 20 | 12 / 0 / 1 / 19 | 100.00% / 92.31% / 5.00% | 84.62% | 0 | — / 0.00% |
| holdout_8 / holdout_real_6 | B3 | 73 = 22 + 51 | 16 / 6 / 10 / 41 | 72.73% / 61.54% / 19.61% | 61.54% | 0 | 0.00% / 0.00% |
| holdout_8 / holdout_real_6 | B3+cov | 73 = 22 + 51 | 16 / 6 / 0 / 51 | 72.73% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |
| holdout_8 / holdout_real_6 | B3+cov+inv | 73 = 22 + 51 | 22 / 0 / 0 / 51 | 100.00% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |
| holdout_8 / holdout_real_6 | AGM-Hardened | 73 = 22 + 51 | 22 / 0 / 0 / 51 | 100.00% / 100.00% / 0.00% | 100.00% | 0 | 0.00% / 0.00% |

## Adjacent decisions that differ from Hardened

The trace records the actual previous record's declared paths, the recompiled required paths, and the common semantic engine's repair-scope and compiled-scope flags.

| Dataset | Trajectory / round | Variant | Obligation | Truth | Variant / Hardened | Cause |
| --- | --- | --- | --- | --- | --- | --- |
| regression_30 | S01 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S02 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S02 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S03 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S04 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S05 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S05 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S06 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S07 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S08 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S08 / 2 | B3+cov | O-TEST-EXPLANATION | retain | retain/invalidate | Hardened includes an explicit repair-scope extension outside the literal path intersection. |
| regression_30 | S08 / 2 | B3+cov+inv | O-TEST-EXPLANATION | retain | retain/invalidate | Hardened includes an explicit repair-scope extension outside the literal path intersection. |
| regression_30 | S08 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S09 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S09 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S10 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | S11 / 2 | B3+cov | O-AGENT-SCOPE | retain | retain/invalidate | Hardened includes an explicit repair-scope extension outside the literal path intersection. |
| regression_30 | S11 / 2 | B3+cov+inv | O-AGENT-SCOPE | retain | retain/invalidate | Hardened includes an explicit repair-scope extension outside the literal path intersection. |
| regression_30 | S11 / 2 | B3+cov+inv | O-CHANGED-FILES | retain | retain/invalidate | Hardened includes an explicit repair-scope extension outside the literal path intersection. |
| regression_30 | R03 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R06 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R07 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R08 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R08 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R09 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R09 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R10 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R11 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R12 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R13 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R15 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R16 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R17 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| regression_30 | R18 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| holdout_8 | H01 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| holdout_8 | H04 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| holdout_8 | H04 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| holdout_8 | H04 / 4 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| holdout_8 | H05 / 2 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| holdout_8 | H05 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
| holdout_8 | H08 / 3 | B3+cov | O-CHANGED-FILES | retain | invalidate/retain | B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself. |
