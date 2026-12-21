# Zippto Night Owl — 12 Business Question Answers (M3)

| q_no | question | answer | detail_file | sql_file |
| --- | --- | --- | --- | --- |
| Q1 | How many **delivered orders** are there after cleaning (all 16 weeks)? | 316,981 | outputs/q01_result.csv | sql/q01.sql |
| Q2 | What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities. | #1 Bengaluru INR 32,123,771.74; #2 Mumbai INR 29,164,027.49; #3 Gurugram INR 17,017,372.66; #4 Hyderabad INR 16,815,852.52 | outputs/q02_result.csv | sql/q02.sql |
| Q3 | What **share of orders** since launch are night orders (%)? | 16.89% (29,343 / 173,726) | outputs/q03_result.csv | sql/q03.sql |
| Q4 | What is the **average order value** (GMV) of night orders and of day orders since launch? | Night INR 475.08 vs Day INR 575.30 | outputs/q04_result.csv | sql/q04.sql |
| Q5 | What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch? | Night 80.31% vs Day 66.58% | outputs/q05_result.csv | sql/q05.sql |
| Q6 | What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)? | Night INR -29.98 vs Day INR 88.03 | outputs/q06_result.csv | sql/q06.sql |
| Q7 | Which **city** has the most negative contribution margin per night order? | Hyderabad (INR -60.78 per night order) | outputs/q07_result.csv | sql/q07.sql |
| Q8 | What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more? | 85.72% (7,687 / 8,968) | outputs/q08_result.csv | sql/q08.sql |
| Q9 | What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch? | Night 2.72% vs Day 1.81% | outputs/q09_result.csv | sql/q09.sql |
| Q10 | How many **duplicate order rows** did you remove? | 3,702 | outputs/q10_result.csv | sql/q10.sql |
| Q11 | How many **raw rows** have timestamps stamped in UTC? | 102,224 | outputs/q11_result.csv | sql/q11.sql |
| Q12 | Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift? | free_delivery 0.7467 vs control 0.6501 (+14.85% lift) | outputs/q12_result.csv | sql/q12.sql |
