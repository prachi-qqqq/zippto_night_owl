# Schema Profile

## `cost_rider_by_hour.csv`

- **Row count:** 24
- **Columns (2):** `hour`, `rider_cost_per_order`

### Empty string counts per column

| column | empty_exact | empty_after_strip |
| --- | --- | --- |
| hour | 0 | 0 |
| rider_cost_per_order | 0 | 0 |

### Sample rows (first 5)

| hour | rider_cost_per_order |
| --- | --- |
| 0 | 58.0 |
| 1 | 58.0 |
| 2 | 58.0 |
| 3 | 58.0 |
| 4 | 42.0 |

## `customers.csv`

- **Row count:** 42,000
- **Columns (3):** `customer_id`, `city`, `signup_date`

### Empty string counts per column

| column | empty_exact | empty_after_strip |
| --- | --- | --- |
| customer_id | 0 | 0 |
| city | 0 | 0 |
| signup_date | 0 | 0 |

### Sample rows (first 5)

| customer_id | city | signup_date |
| --- | --- | --- |
| C000000 | Bengaluru | 2026-04-28 |
| C000001 | Mumbai | 2026-02-14 |
| C000002 | Mumbai | 2026-07-30 |
| C000003 | Mumbai | 2026-06-20 |
| C000004 | Mumbai | 2025-09-30 |

## `experiment_assignment.csv`

- **Row count:** 42,000
- **Columns (3):** `customer_id`, `experiment_group`, `assigned_at`

### Empty string counts per column

| column | empty_exact | empty_after_strip |
| --- | --- | --- |
| customer_id | 0 | 0 |
| experiment_group | 0 | 0 |
| assigned_at | 0 | 0 |

### Sample rows (first 5)

| customer_id | experiment_group | assigned_at |
| --- | --- | --- |
| C000000 | control | 2026-09-28 |
| C000001 | free_delivery | 2026-09-28 |
| C000002 | free_delivery | 2026-09-28 |
| C000003 | free_delivery | 2026-09-28 |
| C000004 | control | 2026-09-28 |

## `orders.csv`

- **Row count:** 340,249
- **Columns (15):** `order_id`, `customer_id`, `store_id`, `rider_id`, `city`, `created_at`, `source_system`, `status`, `gmv`, `discount`, `delivery_fee`, `promo_code`, `promised_minutes`, `delivered_minutes`, `is_test`

### Empty string counts per column

| column | empty_exact | empty_after_strip |
| --- | --- | --- |
| order_id | 0 | 0 |
| customer_id | 0 | 0 |
| store_id | 0 | 0 |
| rider_id | 0 | 0 |
| city | 0 | 0 |
| created_at | 0 | 0 |
| source_system | 0 | 0 |
| status | 0 | 0 |
| gmv | 0 | 0 |
| discount | 0 | 0 |
| delivery_fee | 0 | 0 |
| promo_code | 280,899 | 280,899 |
| promised_minutes | 0 | 0 |
| delivered_minutes | 18,921 | 18,921 |
| is_test | 0 | 0 |

### Sample rows (first 5)

| order_id | customer_id | store_id | rider_id | city | created_at | source_system | status | gmv | discount | delivery_fee | promo_code | promised_minutes | delivered_minutes | is_test |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| O0070731 | C035633 | SGUR06 | RGUR039 | Gurugram | 2026-08-24T13:17:47Z | legacy_pos | DELIVERED | 675.72 | 0.0 | 15.0 |  | 10 | 13.0 | False |
| O0281663 | C000552 | SMUM04 | RMUM037 | mumbai | 2026-11-10 18:02:19 | app | DELIVERED | 491.49 | 0.0 | 15.0 |  | 10 | 9.0 | False |
| O0129039 | C001505 | SBEN04 | RBEN045 | Bengaluru | 2026-09-22 07:25:16 | app | DELIVERED | 953.03 | 0.0 | 15.0 |  | 10 | 10.0 | False |
| O0012332 | C028320 | SBEN02 | RBEN015 | bengaluru  | 2026-08-04 12:01:43 | app | DELIVERED | 881.92 | 0.0 | 15.0 |  | 10 | 9.0 | False |
| O0007271 | C016718 | SBEN04 | RBEN038 | Bengaluru | 2026-08-09 14:55:58 | app | DELIVERED | 668.43 | 0.0 | 15.0 |  | 10 | 7.0 | False |

## `riders.csv`

- **Row count:** 240
- **Columns (2):** `rider_id`, `city`

### Empty string counts per column

| column | empty_exact | empty_after_strip |
| --- | --- | --- |
| rider_id | 0 | 0 |
| city | 0 | 0 |

### Sample rows (first 5)

| rider_id | city |
| --- | --- |
| RBEN000 | Bengaluru |
| RBEN001 | Bengaluru |
| RBEN002 | Bengaluru |
| RBEN003 | Bengaluru |
| RBEN004 | Bengaluru |

## `stores.csv`

- **Row count:** 28
- **Columns (3):** `store_id`, `city`, `night_enabled`

### Empty string counts per column

| column | empty_exact | empty_after_strip |
| --- | --- | --- |
| store_id | 0 | 0 |
| city | 0 | 0 |
| night_enabled | 0 | 0 |

### Sample rows (first 5)

| store_id | city | night_enabled |
| --- | --- | --- |
| SBEN00 | Bengaluru | True |
| SBEN01 | Bengaluru | True |
| SBEN02 | Bengaluru | True |
| SBEN03 | Bengaluru | True |
| SBEN04 | Bengaluru | False |

## Extra Profiling: `orders.csv`

### Resolved column mapping

| logical | raw | group |
| --- | --- | --- |
| order_id | order_id | required |
| customer_id | customer_id | required |
| store_id | store_id | required |
| placed_at | created_at | required |
| source_system | source_system | required |
| status | status | required |
| gmv | gmv | required |
| discount | discount | required |
| delivery_fee | delivery_fee | required |
| promised_min | promised_minutes | required |
| delivered_min | delivered_minutes | required |
| city | city | optional |
| promo_code | promo_code | optional |
| rider_id | rider_id | optional |
| is_test | is_test | optional |

### Distinct values: `status` (logical: `status`, 3 distinct)

| raw_value | count |
| --- | --- |
| 'DELIVERED' | 321,328 |
| 'REFUNDED' | 10,128 |
| 'CANCELLED' | 8,793 |

### Distinct values: `source_system` (logical: `source_system`, 2 distinct)

| raw_value | count |
| --- | --- |
| 'app' | 238,025 |
| 'legacy_pos' | 102,224 |

### Distinct values: `city` (logical: `city`, 13 distinct)

| raw_value | count |
| --- | --- |
| 'Bengaluru' | 80,300 |
| 'Mumbai' | 72,839 |
| 'Gurugram' | 42,640 |
| 'Hyderabad' | 42,111 |
| 'Bombay' | 15,687 |
| 'mumbai' | 15,577 |
| 'bengaluru ' | 11,624 |
| 'Bangalore' | 11,578 |
| 'BLR' | 11,501 |
| 'Gurgaon' | 9,228 |
| 'gurugram' | 9,088 |
| 'hyderabad ' | 9,041 |
| 'Hyd' | 9,035 |

### Top 30 values: `promo_code` (logical: `promo_code`, 3 distinct total)

| raw_value | count |
| --- | --- |
| '' | 280,899 |
| 'SAVE15' | 53,726 |
| 'NIGHT15' | 5,624 |

### Timestamp strings: `created_at`

- **Min raw timestamp string:** `2026-08-03 06:00:31`
- **Max raw timestamp string:** `2026-11-23 04:33:26`

#### 10 sample timestamp strings per `source_system` value

| source_system | sample_n | raw_timestamp |
| --- | --- | --- |
| 'app' | 1 | '2026-11-10 18:02:19' |
| 'app' | 2 | '2026-09-22 07:25:16' |
| 'app' | 3 | '2026-08-04 12:01:43' |
| 'app' | 4 | '2026-08-09 14:55:58' |
| 'app' | 5 | '2026-09-22 22:56:50' |
| 'app' | 6 | '2026-08-16 10:54:20' |
| 'app' | 7 | '2026-09-11 17:21:18' |
| 'app' | 8 | '2026-10-16 00:02:27' |
| 'app' | 9 | '2026-09-29 10:51:53' |
| 'app' | 10 | '2026-11-19 17:30:18' |
| 'legacy_pos' | 1 | '2026-08-24T13:17:47Z' |
| 'legacy_pos' | 2 | '2026-11-18T16:38:54Z' |
| 'legacy_pos' | 3 | '2026-10-21T12:39:11Z' |
| 'legacy_pos' | 4 | '2026-11-19T03:49:39Z' |
| 'legacy_pos' | 5 | '2026-10-11T09:56:18Z' |
| 'legacy_pos' | 6 | '2026-11-14T09:32:07Z' |
| 'legacy_pos' | 7 | '2026-09-18T09:39:12Z' |
| 'legacy_pos' | 8 | '2026-08-24T09:20:40Z' |
| 'legacy_pos' | 9 | '2026-09-27T02:01:14Z' |
| 'legacy_pos' | 10 | '2026-09-16T05:17:23Z' |

### Amount column `gmv` (logical: `gmv`)

- **Rows where `gmv` parses as `< 0`:** 10,128
- **Rows where `gmv` parses as `== 0`:** 0
- **Rows where `gmv` is non-empty & non-numeric:** 0

### Distinct values: `is_test` (logical: `is_test`)

| raw_value | count |
| --- | --- |
| 'False' | 339,332 |
| 'True' | 917 |

## Full text: `cost_sheet.json`

```json
{
 "gross_margin_on_goods": 0.22,
 "packaging_cost_per_order": 7.0,
 "night_store_cost_per_store_per_night_inr": 2300.0,
 "notes": "Net revenue = 22% of (GMV - discount) + delivery fee. Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders."
}
```

## Full text: `cost_rider_by_hour.csv`

```csv
hour,rider_cost_per_order
0,58.0
1,58.0
2,58.0
3,58.0
4,42.0
5,42.0
6,34.0
7,34.0
8,34.0
9,34.0
10,34.0
11,34.0
12,34.0
13,34.0
14,34.0
15,34.0
16,34.0
17,34.0
18,34.0
19,34.0
20,34.0
21,34.0
22,42.0
23,42.0
```
