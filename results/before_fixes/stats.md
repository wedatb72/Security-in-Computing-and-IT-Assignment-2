# Latency analysis

## One-way ANOVA across the 16 configurations

| Endpoint | F | df | p | eta squared | Kruskal-Wallis p | Levene p |
|---|---|---|---|---|---|---|
| search | 408.67 | 15, 464 | < 0.001 | 0.930 | < 0.001 | 0.010 |
| notes | 2.50 | 15, 464 | 0.001 | 0.075 | < 0.001 | 0.663 |
| prescription | 2.20 | 15, 464 | 0.006 | 0.066 | < 0.001 | 0.436 |

## Main effect of each layer (2^4 factorial design)

Bonferroni-corrected alpha = 0.05 / 12 = 0.0042

| Endpoint | Layer | Mean off (ms) | Mean on (ms) | Effect (ms) | Effect (%) | F(1, df) | p | Partial eta squared | Significant |
|---|---|---|---|---|---|---|---|---|---|
| search | app | 0.715 | 0.726 | +0.011 | +1.5 | 3.30 | 0.070 | 0.007 | no |
| search | os | 0.727 | 0.715 | -0.012 | -1.7 | 4.55 | 0.033 | 0.010 | no |
| search | db | 0.656 | 0.786 | +0.130 | +19.9 | 503.14 | < 0.001 | 0.520 | yes |
| search | data | 0.503 | 0.939 | +0.436 | +86.6 | 5608.60 | < 0.001 | 0.924 | yes |
| notes | app | 0.442 | 0.449 | +0.007 | +1.6 | 5.06 | 0.025 | 0.011 | no |
| notes | os | 0.446 | 0.444 | -0.002 | -0.4 | 0.27 | 0.606 | 0.001 | no |
| notes | db | 0.438 | 0.452 | +0.015 | +3.4 | 20.69 | < 0.001 | 0.043 | yes |
| notes | data | 0.443 | 0.448 | +0.005 | +1.1 | 2.45 | 0.119 | 0.005 | no |
| prescription | app | 0.924 | 0.776 | -0.149 | -16.1 | 0.92 | 0.339 | 0.002 | no |
| prescription | os | 0.773 | 0.927 | +0.154 | +19.9 | 0.98 | 0.323 | 0.002 | no |
| prescription | db | 0.867 | 0.833 | -0.034 | -3.9 | 0.05 | 0.827 | 0.000 | no |
| prescription | data | 0.498 | 1.202 | +0.704 | +141.5 | 20.59 | < 0.001 | 0.042 | yes |

## Each configuration against the baseline (Tukey HSD)

| Endpoint | Configuration | Mean (ms) | Difference (ms) | Overhead (%) | Tukey p |
|---|---|---|---|---|---|
| search | data | 0.871 | +0.431 | +97.7 | < 0.001 |
| search | db | 0.550 | +0.109 | +24.7 | < 0.001 |
| search | db+data | 1.020 | +0.580 | +131.5 | < 0.001 |
| search | os | 0.422 | -0.019 | -4.2 | 0.999 |
| search | os+data | 0.866 | +0.425 | +96.5 | < 0.001 |
| search | os+db | 0.571 | +0.131 | +29.7 | < 0.001 |
| search | os+db+data | 0.982 | +0.542 | +122.9 | < 0.001 |
| search | app | 0.459 | +0.019 | +4.2 | 0.999 |
| search | app+data | 0.881 | +0.440 | +99.9 | < 0.001 |
| search | app+db | 0.570 | +0.129 | +29.4 | < 0.001 |
| search | app+db+data | 1.023 | +0.583 | +132.2 | < 0.001 |
| search | app+os | 0.443 | +0.002 | +0.4 | 1.000 |
| search | app+os+data | 0.861 | +0.421 | +95.4 | < 0.001 |
| search | app+os+db | 0.567 | +0.127 | +28.8 | < 0.001 |
| search | app+os+db+data | 1.003 | +0.563 | +127.7 | < 0.001 |
| notes | data | 0.432 | +0.001 | +0.3 | 1.000 |
| notes | db | 0.443 | +0.012 | +2.8 | 0.995 |
| notes | db+data | 0.459 | +0.028 | +6.6 | 0.133 |
| notes | os | 0.436 | +0.005 | +1.1 | 1.000 |
| notes | os+data | 0.430 | -0.001 | -0.2 | 1.000 |
| notes | os+db | 0.453 | +0.023 | +5.2 | 0.499 |
| notes | os+db+data | 0.449 | +0.018 | +4.1 | 0.853 |
| notes | app | 0.446 | +0.016 | +3.6 | 0.947 |
| notes | app+data | 0.446 | +0.016 | +3.6 | 0.941 |
| notes | app+db | 0.448 | +0.017 | +3.9 | 0.898 |
| notes | app+db+data | 0.463 | +0.032 | +7.4 | 0.043 |
| notes | app+os | 0.439 | +0.008 | +1.8 | 1.000 |
| notes | app+os+data | 0.443 | +0.012 | +2.8 | 0.996 |
| notes | app+os+db | 0.446 | +0.015 | +3.5 | 0.956 |
| notes | app+os+db+data | 0.460 | +0.029 | +6.8 | 0.104 |
| prescription | data | 1.015 | +0.588 | +137.9 | 0.994 |
| prescription | db | 0.554 | +0.127 | +29.8 | 1.000 |
| prescription | db+data | 1.091 | +0.665 | +155.8 | 0.981 |
| prescription | os | 0.429 | +0.003 | +0.6 | 1.000 |
| prescription | os+data | 2.204 | +1.777 | +416.6 | 0.006 |
| prescription | os+db | 0.555 | +0.128 | +30.0 | 1.000 |
| prescription | os+db+data | 1.121 | +0.694 | +162.8 | 0.971 |
| prescription | app | 0.443 | +0.016 | +3.8 | 1.000 |
| prescription | app+data | 0.994 | +0.567 | +132.9 | 0.996 |
| prescription | app+db | 0.566 | +0.139 | +32.6 | 1.000 |
| prescription | app+db+data | 1.098 | +0.671 | +157.4 | 0.979 |
| prescription | app+os | 0.445 | +0.018 | +4.3 | 1.000 |
| prescription | app+os+data | 0.981 | +0.554 | +130.0 | 0.997 |
| prescription | app+os+db | 0.566 | +0.140 | +32.7 | 1.000 |
| prescription | app+os+db+data | 1.114 | +0.688 | +161.2 | 0.973 |

**H2 rejected for: data on prescription, data on search, db on notes, db on search**
