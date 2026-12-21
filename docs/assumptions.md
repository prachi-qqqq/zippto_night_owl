# Assumptions (Phase 2 — Please Confirm)

- **Formula used:** Formula **A** (`gross_margin_on_goods` key `gross_margin_on_goods`, value `0.22`).
  - `gross_revenue = gmv * 0.22`
  - `net_revenue = gross_revenue - discount + delivery_fee`
  - `cm_before_store = net_revenue - rider_cost - 7.0`
  - Night store cost is subtracted afterwards from `store_cost_hourly`, never per order.
- **Packaging cost per order:** INR `7.00` (key `packaging_cost_per_order`).
- **Night store cost:** scalar INR 2,300.00 per store per night (key `night_store_cost_per_store_per_night_inr`), split equally across the 4 night hours `0..3` for all `16` night-operating stores × `56` nights (`2026-09-28` .. `2026-11-22`), total INR `2,060,800.00`.
- Rider cost is joined on the IST hour of placement.
- Delivery fee is treated as revenue on top of GMV (not included in GMV).
- Discount is borne by Zippto and subtracted from revenue.
- **Night-operating stores rule:** stores_clean.night_flag in {'1','true','yes','y','t'} (case-insensitive) (`16` stores).

## Discrepancy Noted vs `cost_sheet.json` `notes` Field

- `cost_sheet.json` note says: `"Net revenue = 22% of (GMV - discount) + delivery fee. Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders."`
- Spec Section 3.3 Formula A (implemented here per Rule 1) defines `net_revenue = gm_pct * gmv - discount + delivery_fee` (100% of discount borne by Zippto), whereas the `notes` text implies `gm_pct * (gmv - discount) + delivery_fee` (only `22%` of discount reduces Zippto's net revenue).
- Measured impact per post-launch delivered order:
  - **Night:** Formula A net revenue = INR `105.25` vs note formula = INR `113.71` (difference = `+INR 8.46` per order).
  - **Day:** Formula A net revenue = INR `129.84` vs note formula = INR `138.99` (difference = `+INR 9.15` per order).
