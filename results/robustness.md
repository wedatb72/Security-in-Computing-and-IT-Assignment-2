# Robustness checks for the latency analysis

Bonferroni-corrected alpha = 0.0042 (12 tests per check)

## Main effects on log-transformed response times (2^4 factorial)

| Endpoint | Layer | Ratio on/off (%) | F | p | Significant |
|---|---|---|---|---|---|
| search | app | +1.9 | 7.01 | 0.008 | no |
| search | os | -1.3 | 3.49 | 0.062 | no |
| search | db | +22.1 | 752.19 | < 0.001 | yes |
| search | data | +87.9 | 7514.14 | < 0.001 | yes |
| notes | app | +1.9 | 9.81 | 0.002 | yes |
| notes | os | -0.3 | 0.33 | 0.564 | no |
| notes | db | +3.1 | 27.25 | < 0.001 | yes |
| notes | data | +1.1 | 3.17 | 0.076 | no |
| prescription | app | +0.0 | 0.00 | 0.980 | no |
| prescription | os | +1.6 | 0.89 | 0.346 | no |
| prescription | db | +18.4 | 103.84 | < 0.001 | yes |
| prescription | data | +114.3 | 2116.91 | < 0.001 | yes |

## Medians with and without each layer (Mann-Whitney U)

| Endpoint | Layer | Median off (ms) | Median on (ms) | Difference (ms) | Difference (%) | U | p | Significant |
|---|---|---|---|---|---|---|---|---|
| search | app | 0.799 | 0.805 | +0.006 | +0.8 | 31610 | 0.064 | no |
| search | os | 0.801 | 0.802 | +0.001 | +0.2 | 28250 | 0.718 | no |
| search | db | 0.799 | 0.876 | +0.077 | +9.6 | 42031 | < 0.001 | yes |
| search | data | 0.537 | 0.945 | +0.408 | +75.9 | 57449 | < 0.001 | yes |
| notes | app | 0.433 | 0.444 | +0.011 | +2.5 | 41738 | < 0.001 | yes |
| notes | os | 0.439 | 0.439 | -0.001 | -0.2 | 28044 | 0.619 | no |
| notes | db | 0.434 | 0.443 | +0.009 | +2.0 | 40912 | < 0.001 | yes |
| notes | data | 0.437 | 0.441 | +0.003 | +0.8 | 32312 | 0.021 | no |
| prescription | app | 0.809 | 0.794 | -0.015 | -1.9 | 31426 | 0.084 | no |
| prescription | os | 0.788 | 0.809 | +0.021 | +2.7 | 28879 | 0.959 | no |
| prescription | db | 0.758 | 0.874 | +0.116 | +15.3 | 41780 | < 0.001 | yes |
| prescription | data | 0.535 | 1.053 | +0.518 | +96.8 | 57600 | < 0.001 | yes |

## Levene's test on log-transformed response times

| Endpoint | W | p |
|---|---|---|
| search | 0.99 | 0.460 |
| notes | 0.82 | 0.651 |
| prescription | 1.11 | 0.340 |

## Extreme values (above Q3 + 3 x IQR of their configuration)

None were removed from any analysis. Response times vary very little within a configuration, so the fence is tight and flags many harmless values; the five largest are shown here and all of them are in robustness.json.

- search: 29 of 480 values flagged
- notes: 19 of 480 values flagged
- prescription: 21 of 480 values flagged

| Endpoint | Configuration | Repetition | ms | Cell median (ms) | x median |
|---|---|---|---|---|---|
| prescription | os+data | 29 | 38.175 | 0.967 | 39.5 |
| prescription | data | 14 | 2.336 | 0.954 | 2.4 |
| search | app | 18 | 0.901 | 0.436 | 2.1 |
| notes | db+data | 21 | 0.872 | 0.443 | 2.0 |
| search | none | 26 | 0.814 | 0.419 | 1.9 |

**Significant delays on the log scale:** app on notes, data on prescription, data on search, db on notes, db on prescription, db on search

**Significant delays in the medians:** app on notes, data on prescription, data on search, db on notes, db on prescription, db on search
