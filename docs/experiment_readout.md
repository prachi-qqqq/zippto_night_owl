# Experiment Readout (M4): Night Free Delivery vs Control

- **Growth verdict:** `UP`
- **Economic verdict:** `LOSS`
- **Experiment valid:** `True` (SRM flag: `False`, Balance flag: `False`)

## Randomisation

- Assigned users: `free_delivery = 21,098`, `control = 20,902` (total `42,000`).
- SRM chi-square test (50/50): `p = 0.338879`, `srm_flag = False`.
- Max |SMD| across pre-launch covariates & city indicators: `0.03058`, `balance_flag = False`.
- `tenure_days` NULLs skipped: `0`.

| covariate | mean_treat | mean_control | smd | p_value |
| --- | --- | --- | --- | --- |
| pre_orders | 3.4076 | 3.4141 | -0.0021 | 0.8257 |
| pre_any_order | 0.8682 | 0.8577 | 0.0306 | 0.0017 |
| pre_gmv | 1961.7794 | 1972.9106 | -0.0061 | 0.5337 |
| pre_discount | 40.2372 | 40.5344 | -0.0050 | 0.6093 |
| tenure_days | 253.6172 | 256.5688 | -0.0255 | 0.0088 |
| city_Bengaluru | 0.3439 | 0.3406 | 0.0069 | 0.4925 |
| city_Gurugram | 0.1767 | 0.1817 | -0.0129 | 0.4925 |
| city_Hyderabad | 0.1767 | 0.1785 | -0.0048 | 0.4925 |
| city_Mumbai | 0.3027 | 0.2992 | 0.0077 | 0.4925 |

## Fee check

- `fee_check_ok = True` (free_delivery night avg fee `0.00` < control `25.00`; control night zero-fee share = `0.0000`).

| exp_group | segment | orders | share_zero_fee | avg_delivery_fee |
| --- | --- | --- | --- | --- |
| control | Night | 13589 | 0.0000 | 25.0000 |
| free_delivery | Night | 15754 | 1.0000 | 0.0000 |
| control | Day | 71512 | 0.0000 | 15.0000 |
| free_delivery | Day | 72871 | 0.0000 | 15.0000 |

## Results table

| metric | role | n_treat | n_control | mean_treat | mean_control | diff | ci_low | ci_high | rel_lift_pct | rel_ci_low | rel_ci_high | p_value | p_holm | test |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| night_orders | primary_growth | 21098 | 20902 | 0.7467 | 0.6501 | 0.0966 | 0.0668 | 0.1257 | 14.8550 | 10.0558 | 19.7318 | 0.0000 |  | welch_t + bootstrap_10000 |
| total_cm_adj | primary_economic | 21098 | 20902 | 316.4341 | 325.3534 | -8.9193 | -14.6493 | -3.2789 | -2.7414 | -4.4642 | -1.0166 | 0.0022 |  | welch_t + bootstrap_10000 |
| night_converted | secondary | 21098 | 20902 | 0.2153 | 0.2118 | 0.0035 | -0.0043 | 0.0114 | 1.6675 | -1.9695 | 5.4173 | 0.3773 | 0.5503 | proportions_ztest + wald_ci |
| total_orders | secondary | 21098 | 20902 | 4.2006 | 4.0714 | 0.1292 | 0.0632 | 0.1929 | 3.1735 | 1.5396 | 4.7801 | 0.0001 | 0.0003 | welch_t + bootstrap_10000 |
| day_orders | guardrail | 21098 | 20902 | 3.4539 | 3.4213 | 0.0326 | -0.0274 | 0.0900 | 0.9537 | -0.7921 | 2.6545 | 0.2752 | 0.5503 | welch_t + bootstrap_10000 |
| night_gmv | secondary | 21098 | 20902 | 355.0855 | 308.5141 | 46.5714 | 31.9022 | 60.7771 | 15.0954 | 10.1310 | 20.1301 | 0.0000 | 0.0000 | welch_t + bootstrap_10000 |
| night_cm_adj | secondary | 21098 | 20902 | 19.4614 | 32.8776 | -13.4162 | -14.8833 | -11.9790 | -40.8065 | -44.1258 | -37.3801 | 0.0000 | 0.0000 | welch_t + bootstrap_10000 |
| night_aov | secondary | 21098 | 20902 | 475.5359 | 474.5427 | 0.9932 | -4.2054 | 6.2362 | 0.2093 | -0.8818 | 1.3234 |  |  | ratio_bootstrap_10000 |

## Novelty

- Weeks 1-2 relative lift (`lift_early`): `31.90%`
- Weeks 7-8 relative lift (`lift_late`): `3.67%`
- Welch t-test on per-user delta `(wk 7-8) - (wk 1-2)`: `p = 0.000000`
- `novelty_flag = True`

| week | mean_treat | mean_control | diff | ci_low | ci_high | lift_pct |
| --- | --- | --- | --- | --- | --- | --- |
| 1.0000 | 0.1084 | 0.0794 | 0.0290 | 0.0222 | 0.0358 | 36.5735 |
| 2.0000 | 0.1003 | 0.0789 | 0.0214 | 0.0149 | 0.0280 | 27.1882 |
| 3.0000 | 0.0954 | 0.0851 | 0.0103 | 0.0037 | 0.0169 | 12.0466 |
| 4.0000 | 0.0904 | 0.0790 | 0.0114 | 0.0051 | 0.0177 | 14.4234 |
| 5.0000 | 0.0883 | 0.0801 | 0.0082 | 0.0019 | 0.0145 | 10.1906 |
| 6.0000 | 0.0917 | 0.0815 | 0.0102 | 0.0038 | 0.0166 | 12.5093 |
| 7.0000 | 0.0880 | 0.0819 | 0.0061 | -0.0003 | 0.0125 | 7.4668 |
| 8.0000 | 0.0842 | 0.0843 | -0.0000 | -0.0063 | 0.0063 | -0.0289 |

## By city (exploratory)

_Exploratory breakdown only; Holm-adjusted across all rows below; never changes the overall verdict._

| city | metric | n_treat | n_control | mean_treat | mean_control | diff | ci_low | ci_high | p_value | p_holm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | night_orders | 7255 | 7119 | 0.7359 | 0.6646 | 0.0713 | 0.0196 | 0.1213 | 0.0057 | 0.0284 |
| Bengaluru | total_cm_adj | 7255 | 7119 | 316.3978 | 316.4001 | -0.0023 | -9.6172 | 9.7484 | 0.9996 | 0.9996 |
| Gurugram | night_orders | 3729 | 3798 | 0.7654 | 0.6280 | 0.1374 | 0.0672 | 0.2062 | 0.0001 | 0.0010 |
| Gurugram | total_cm_adj | 3729 | 3798 | 315.9920 | 323.9514 | -7.9594 | -21.3500 | 5.4370 | 0.2455 | 0.4911 |
| Hyderabad | night_orders | 3727 | 3731 | 0.7124 | 0.6449 | 0.0675 | -0.0001 | 0.1375 | 0.0558 | 0.1673 |
| Hyderabad | total_cm_adj | 3727 | 3731 | 308.9813 | 331.1779 | -22.1966 | -35.6971 | -8.4677 | 0.0013 | 0.0077 |
| Mumbai | night_orders | 6387 | 6254 | 0.7681 | 0.6503 | 0.1178 | 0.0645 | 0.1721 | 0.0000 | 0.0002 |
| Mumbai | total_cm_adj | 6387 | 6254 | 321.0823 | 332.9217 | -11.8394 | -22.4713 | -0.8562 | 0.0289 | 0.1158 |

## Limits

- The test has 8 weeks of data; long-run behaviour is unknown.
- Night store cost is fixed and not allocated to users.
- Users may share households or devices, so some contamination is possible.
- City results are exploratory.
