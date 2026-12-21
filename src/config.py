from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "outputs"
DOCS = ROOT / "docs"
DB_PATH = ROOT / "data" / "warehouse.duckdb"

DATASET_URL = "https://github.com/neeraj0786/aiopen-r2-datasets/releases/download/v1/zippto_night_owl_v1.zip"

DATA_START_IST = "2026-08-03 00:00:00"   # week 1 starts here
LAUNCH_IST = "2026-09-28 00:00:00"       # night delivery launch
LAST_NIGHT_DATE = "2026-11-22"           # 56 nights since launch: 2026-09-28 .. 2026-11-22
NIGHT_HOURS = [0, 1, 2, 3]
IST_OFFSET_MINUTES = 330
SEED = 42

# logical name -> list of accepted raw column names (case-insensitive, exact match after strip)
ALIASES = {
  "orders": {
    "order_id":      ["order_id", "orderid", "id"],
    "customer_id":   ["customer_id", "user_id", "cust_id"],
    "store_id":      ["store_id", "dark_store_id"],
    "placed_at":     ["placed_at", "order_ts", "order_time", "order_timestamp", "created_at", "timestamp", "order_datetime", "placed_ts"],
    "source_system": ["source_system"],
    "status":        ["status", "order_status"],
    "gmv":           ["gmv", "order_value", "order_amount", "item_total", "subtotal", "amount"],
    "discount":      ["discount", "discount_amount", "promo_discount"],
    "delivery_fee":  ["delivery_fee", "delivery_charge", "delivery_fees"],
    "promised_min":  ["promised_min", "promised_minutes", "promised_delivery_min", "promised_mins"],
    "delivered_min": ["delivered_min", "delivered_minutes", "delivery_min", "delivery_minutes", "delivered_mins"],
  },
  "orders_optional": {
    "city":       ["city", "city_name"],
    "promo_code": ["promo_code", "promo"],
    "rider_id":   ["rider_id"],
    "is_test":    ["is_test", "test_flag", "test_order"],
  },
  "customers": {
    "customer_id": ["customer_id", "user_id", "id"],
  },
  "customers_optional": {
    "city":        ["city", "city_name"],
    "signup_date": ["signup_date", "created_at", "joined_at", "registered_at", "signup_ts"],
    "name":        ["name", "customer_name", "full_name"],
    "email":       ["email", "email_id"],
  },
  "stores": {
    "store_id": ["store_id", "id", "dark_store_id"],
    "city":     ["city", "city_name"],
  },
  "stores_optional": {
    "night_flag": ["night_enabled", "is_night_store", "night_flag", "has_night", "night_store", "night_open"],
  },
}

# normalisation key = lowercase, keep only a-z. Any key not listed here is a BLOCKER.
CITY_ALIASES = {
  "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "bengalooru": "Bengaluru", "bangaluru": "Bengaluru", "blr": "Bengaluru",
  "mumbai": "Mumbai", "bombay": "Mumbai", "mum": "Mumbai",
  "delhi": "Delhi", "newdelhi": "Delhi", "dilli": "Delhi",
  "gurgaon": "Gurugram", "gurugram": "Gurugram",
  "hyderabad": "Hyderabad", "hydrabad": "Hyderabad", "hyd": "Hyderabad",
  "pune": "Pune", "poona": "Pune",
  "chennai": "Chennai", "madras": "Chennai",
  "kolkata": "Kolkata", "calcutta": "Kolkata",
  "noida": "Noida", "ahmedabad": "Ahmedabad", "jaipur": "Jaipur",
}
