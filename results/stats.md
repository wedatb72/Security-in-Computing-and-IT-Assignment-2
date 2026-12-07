# Latency analysis

## One-way ANOVA across the 16 configurations

| Endpoint | F | df | p | eta squared | Kruskal-Wallis p | Levene p |
|---|---|---|---|---|---|---|
| search | 2.08 | 15, 464 | 0.010 | 0.063 | < 0.001 | 0.406 |
| notes | 3.76 | 15, 464 | < 0.001 | 0.108 | < 0.001 | 0.640 |
| prescription | 793.98 | 15, 464 | < 0.001 | 0.963 | < 0.001 | < 0.001 |

## Main effect of each layer (2^4 factorial design)

Bonferroni-corrected alpha = 0.05 / 12 = 0.0042

| Endpoint | Layer | Mean off (ms) | Mean on (ms) | Effect (ms) | Effect (%) | F(1, df) | p | Partial eta squared | Significant |
|---|---|---|---|---|---|---|---|---|---|
| search | app | 0.770 | 0.958 | +0.189 | +24.5 | 1.24 | 0.267 | 0.003 | no |
| search | os | 0.777 | 0.951 | +0.175 | +22.5 | 1.06 | 0.304 | 0.002 | no |
| search | db | 0.879 | 0.849 | -0.031 | -3.5 | 0.03 | 0.857 | 0.000 | no |
| search | data | 0.506 | 1.223 | +0.717 | +141.8 | 17.87 | < 0.001 | 0.037 | yes |
| notes | app | 0.439 | 0.454 | +0.015 | +3.4 | 19.89 | < 0.001 | 0.041 | yes |
| notes | os | 0.447 | 0.446 | -0.000 | -0.0 | 0.00 | 0.986 | 0.000 | no |
| notes | db | 0.438 | 0.455 | +0.016 | +3.7 | 23.62 | < 0.001 | 0.048 | yes |
| notes | data | 0.445 | 0.448 | +0.002 | +0.5 | 0.44 | 0.506 | 0.001 | no |
| prescription | app | 0.828 | 0.834 | +0.006 | +0.8 | 1.08 | 0.299 | 0.002 | no |
| prescription | os | 0.828 | 0.834 | +0.006 | +0.7 | 0.83 | 0.362 | 0.002 | no |
| prescription | db | 0.760 | 0.903 | +0.143 | +18.8 | 544.15 | < 0.001 | 0.540 | yes |
| prescription | data | 0.504 | 1.158 | +0.654 | +129.7 | 11348.70 | < 0.001 | 0.961 | yes |

## Each configuration against the baseline (Tukey HSD)

| Endpoint | Configuration | Mean (ms) | Difference (ms) | Overhead (%) | Tukey p |
|---|---|---|---|---|---|
| search | data | 0.949 | +0.519 | +120.5 | 0.999 |
| search | db | 0.562 | +0.131 | +30.5 | 1.000 |
| search | db+data | 1.119 | +0.689 | +160.0 | 0.988 |
| search | os | 0.425 | -0.005 | -1.2 | 1.000 |
| search | os+data | 0.995 | +0.564 | +131.1 | 0.999 |
| search | os+db | 0.571 | +0.140 | +32.6 | 1.000 |
| search | os+db+data | 1.107 | +0.677 | +157.2 | 0.990 |
| search | app | 0.448 | +0.017 | +4.1 | 1.000 |
| search | app+data | 1.002 | +0.571 | +132.7 | 0.998 |
| search | app+db | 0.578 | +0.148 | +34.3 | 1.000 |
| search | app+db+data | 1.126 | +0.696 | +161.7 | 0.987 |
| search | app+os | 0.434 | +0.004 | +0.8 | 1.000 |
| search | app+os+data | 2.352 | +1.921 | +446.4 | 0.007 |
| search | app+os+db | 0.597 | +0.166 | +38.7 | 1.000 |
| search | app+os+db+data | 1.131 | +0.700 | +162.7 | 0.986 |
| notes | data | 0.429 | -0.001 | -0.1 | 1.000 |
| notes | db | 0.444 | +0.014 | +3.4 | 0.981 |
| notes | db+data | 0.445 | +0.016 | +3.6 | 0.961 |
| notes | os | 0.426 | -0.003 | -0.8 | 1.000 |
| notes | os+data | 0.429 | -0.001 | -0.1 | 1.000 |
| notes | os+db | 0.447 | +0.018 | +4.1 | 0.900 |
| notes | os+db+data | 0.463 | +0.034 | +7.9 | 0.038 |
| notes | app | 0.450 | +0.021 | +4.8 | 0.732 |
| notes | app+data | 0.447 | +0.018 | +4.2 | 0.885 |
| notes | app+db | 0.471 | +0.042 | +9.7 | 0.002 |
| notes | app+db+data | 0.457 | +0.028 | +6.4 | 0.221 |
| notes | app+os | 0.444 | +0.014 | +3.4 | 0.981 |
| notes | app+os+data | 0.452 | +0.023 | +5.4 | 0.536 |
| notes | app+os+db | 0.452 | +0.023 | +5.3 | 0.555 |
| notes | app+os+db+data | 0.459 | +0.029 | +6.8 | 0.152 |
| prescription | data | 1.085 | +0.656 | +152.7 | < 0.001 |
| prescription | db | 0.573 | +0.143 | +33.4 | < 0.001 |
| prescription | db+data | 1.202 | +0.772 | +179.9 | < 0.001 |
| prescription | os | 0.435 | +0.006 | +1.3 | 1.000 |
| prescription | os+data | 1.076 | +0.647 | +150.7 | < 0.001 |
| prescription | os+db | 0.561 | +0.131 | +30.6 | < 0.001 |
| prescription | os+db+data | 1.265 | +0.835 | +194.6 | < 0.001 |
| prescription | app | 0.440 | +0.010 | +2.4 | 1.000 |
| prescription | app+data | 1.086 | +0.657 | +153.1 | < 0.001 |
| prescription | app+db | 0.578 | +0.149 | +34.7 | < 0.001 |
| prescription | app+db+data | 1.235 | +0.806 | +187.7 | < 0.001 |
| prescription | app+os | 0.440 | +0.011 | +2.5 | 1.000 |
| prescription | app+os+data | 1.086 | +0.656 | +152.9 | < 0.001 |
| prescription | app+os+db | 0.579 | +0.150 | +34.8 | < 0.001 |
| prescription | app+os+db+data | 1.231 | +0.802 | +186.8 | < 0.001 |

**H2 rejected for: app on notes, data on prescription, data on search, db on notes, db on prescription**
