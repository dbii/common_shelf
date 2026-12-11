# Merge rules checked by hand

Written by `eval/merge_eval.py`, which reads private data, so it cannot be rerun from a clone. The pairs and answers are in `eval/merge-check.tsv`; `eval/merge-key.tsv` says which set each came from. The checker answered without seeing the key.

## Pairs the rules merged on their own

All 63 pairs were checked: 63 same, 0 different, 0 unsure.
Precision: 63 of 63 = 1.000 (unsure left out).

## Pairs the rules left apart that look alike

| Stratum | Checked | Same (missed merges) | Different | Unsure |
|---|---|---|---|---|
| close | 25 of 35 | 0 | 21 | 4 |
| loose | 25 of 191 | 0 | 25 | 0 |

Missed merges found: 0. These are counts in a sample, not estimates for every near pair.
