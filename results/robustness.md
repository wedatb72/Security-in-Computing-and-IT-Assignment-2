# Robustness checks for the latency analysis

Bonferroni-corrected alpha = 0.0042 (12 tests per check)

## Main effects on log-transformed response times (2^4 factorial)

| Endpoint | Layer | Ratio on/off (%) | F | p | Significant |
|---|---|---|---|---|---|
| search | app | +4.7 | 6.72 | 0.010 | no |
| search | os | +1.8 | 1.00 | 0.317 | no |
| search | db | +21.4 | 122.57 | < 0.001 | yes |
| search | data | +112.6 | 1847.61 | < 0.001 | yes |
| notes | app | +3.3 | 31.58 | < 0.001 | yes |
| notes | os | +0.0 | 0.00 | 0.994 | no |
| notes | db | +3.6 | 37.18 | < 0.001 | yes |
| notes | data | +0.5 | 0.81 | 0.369 | no |
| prescription | app | +1.2 | 4.42 | 0.036 | no |
| prescription | os | +0.3 | 0.36 | 0.547 | no |
| prescription | db | +22.3 | 1224.84 | < 0.001 | yes |
| prescription | data | +131.0 | 21199.68 | < 0.001 | yes |

## Medians with and without each layer (Mann-Whitney U)

| Endpoint | Layer | Median off (ms) | Median on (ms) | Difference (ms) | Difference (%) | U | p | Significant |
|---|---|---|---|---|---|---|---|---|
| search | app | 0.861 | 0.917 | +0.056 | +6.5 | 33127 | 0.004 | no |
| search | os | 0.861 | 0.912 | +0.051 | +5.9 | 28846 | 0.976 | no |
| search | db | 0.861 | 0.982 | +0.121 | +14.1 | 41530 | < 0.001 | yes |
| search | data | 0.544 | 1.063 | +0.519 | +95.5 | 57575 | < 0.001 | yes |
| notes | app | 0.435 | 0.448 | +0.013 | +2.9 | 43520 | < 0.001 | yes |
| notes | os | 0.442 | 0.441 | -0.000 | -0.1 | 28265 | 0.725 | no |
| notes | db | 0.434 | 0.448 | +0.014 | +3.2 | 44516 | < 0.001 | yes |
| notes | data | 0.440 | 0.442 | +0.002 | +0.5 | 31015 | 0.145 | no |
| prescription | app | 0.883 | 0.887 | +0.004 | +0.4 | 31541 | 0.071 | no |
| prescription | os | 0.885 | 0.876 | -0.009 | -1.0 | 28848 | 0.975 | no |
| prescription | db | 0.840 | 0.956 | +0.116 | +13.8 | 41758 | < 0.001 | yes |
| prescription | data | 0.541 | 1.170 | +0.629 | +116.2 | 57600 | < 0.001 | yes |

## Levene's test on log-transformed response times

| Endpoint | W | p |
|---|---|---|
| search | 1.27 | 0.214 |
| notes | 0.80 | 0.675 |
| prescription | 1.73 | 0.042 |

## Extreme values (above Q3 + 3 x IQR of their configuration)

None were removed from any analysis. Response times vary very little within a configuration, so the fence is tight and flags many harmless values; the five largest are shown here and all of them are in robustness.json.

- search: 35 of 480 values flagged
- notes: 16 of 480 values flagged
- prescription: 34 of 480 values flagged

| Endpoint | Configuration | Repetition | ms | Cell median (ms) | x median |
|---|---|---|---|---|---|
| search | app+os+data | 28 | 41.630 | 0.948 | 43.9 |
| search | os+data | 0 | 2.690 | 0.937 | 2.9 |
| notes | app+db | 19 | 0.978 | 0.451 | 2.2 |
| search | none | 12 | 0.824 | 0.415 | 2.0 |
| notes | os+db+data | 26 | 0.794 | 0.444 | 1.8 |

**Significant delays on the log scale:** app on notes, data on prescription, data on search, db on notes, db on prescription, db on search

**Significant delays in the medians:** app on notes, data on prescription, data on search, db on notes, db on prescription, db on search
