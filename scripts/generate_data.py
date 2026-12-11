"""
generate_data.py
Generates deterministic synthetic e-commerce data (300 customers, 40 merchants,
~450 payment methods, and exactly 5,000 transactions) with realistic normal
activity and planted fraud scenarios:
  1. Unusual spending (high amount relative to customer baseline)
  2. Duplicate payments (same customer, merchant, amount within <= 10 mins)
  3. Rapid transactions / velocity bursts (3+ transactions within 5 mins)
  4. Location anomalies (foreign country & impossible travel < 2 hours)
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

SEED = 42
TOTAL_TRANSACTIONS = 5000

COUNTRIES = [
    ("US", ["New York", "Austin", "Chicago", "Seattle", "Miami"]),
    ("CA", ["Toronto", "Vancouver", "Montreal"]),
    ("GB", ["London", "Manchester", "Birmingham"]),
    ("DE", ["Berlin", "Munich", "Hamburg"]),
    ("IN", ["Bengaluru", "Mumbai", "Delhi"]),
    ("AU", ["Sydney", "Melbourne"]),
]

MERCHANT_CATEGORIES = [
    ("Electronics", False),
    ("Fashion & Apparel", False),
    ("Groceries", False),
    ("Home & Kitchen", False),
    ("Books & Media", False),
    ("Travel & Airlines", True),
    ("Digital Gift Cards", True),
    ("Luxury Jewelry", True),
    ("Crypto & Gaming", True),
]

FIRST_NAMES = [
    "Aarav", "Emma", "Liam", "Sophia", "Noah", "Olivia", "Ethan", "Maya",
    "Lucas", "Ava", "Mason", "Isabella", "Rohan", "Mia", "Elijah", "Ananya",
    "James", "Charlotte", "Benjamin", "Amelia", "Daniel", "Harper", "Vikram", "Chloe",
]

LAST_NAMES = [
    "Sharma", "Smith", "Johnson", "Patel", "Williams", "Brown", "Jones", "Garcia",
    "Miller", "Davis", "Martinez", "Wilson", "Anderson", "Taylor", "Thomas", "Moore",
    "Nair", "Kapoor", "Martin", "Lee", "Thompson", "White", "Harris", "Clark",
]


def random_ip(rng: random.Random) -> str:
    return f"{rng.randint(11, 223)}.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"


def generate_all(output_dir: Path) -> dict[str, int]:
    rng = random.Random(SEED)
    output_dir.mkdir(parents=True, exist_ok=True)
    base_time = datetime(2026, 1, 1, 8, 0, 0)

    # 1. Customers (300)
    customers = []
    customer_baselines = {}
    for cid in range(1, 301):
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        country, cities = rng.choice(COUNTRIES)
        city = rng.choice(cities)
        tier = rng.choices(["LOW", "MEDIUM", "HIGH"], weights=[0.80, 0.15, 0.05])[0]
        created_at = base_time - timedelta(days=rng.randint(30, 720))
        customers.append({
            "customer_id": cid,
            "full_name": f"{first} {last}",
            "email": f"{first.lower()}.{last.lower()}.{cid}@example.com",
            "home_country": country,
            "home_city": city,
            "account_created_at": created_at.strftime("%Y-%m-%d %H:%M:%S"),
            "risk_tier": tier,
        })
        # Personal normal spend mean (USD)
        customer_baselines[cid] = {
            "country": country,
            "city": city,
            "mean_spend": rng.uniform(35.0, 180.0),
            "device_id": f"dev-{cid:04d}-{rng.randint(1000, 9999)}",
        }

    # 2. Merchants (40)
    merchants = []
    for mid in range(1, 41):
        cat, is_high_risk = rng.choice(MERCHANT_CATEGORIES)
        country, _ = rng.choice(COUNTRIES)
        merchants.append({
            "merchant_id": mid,
            "merchant_name": f"{cat.split()[0]}Hub #{mid}",
            "category": cat,
            "country": country,
            "is_high_risk_category": str(is_high_risk).lower(),
        })

    # 3. Payment Methods (~450)
    payment_methods = []
    customer_pms: dict[int, list[int]] = {cid: [] for cid in range(1, 301)}
    pm_id = 1
    for cid in range(1, 301):
        num_pms = rng.choices([1, 2, 3], weights=[0.55, 0.35, 0.10])[0]
        for idx in range(num_pms):
            mtype = rng.choice(["CREDIT_CARD", "DEBIT_CARD", "DIGITAL_WALLET", "BANK_TRANSFER"])
            last4 = f"{rng.randint(1000, 9999)}" if "CARD" in mtype else ""
            is_verified = "true" if (idx == 0 or rng.random() > 0.12) else "false"
            created_at = base_time - timedelta(days=rng.randint(10, 365))
            payment_methods.append({
                "payment_method_id": pm_id,
                "customer_id": cid,
                "method_type": mtype,
                "card_last4": last4,
                "is_verified": is_verified,
                "created_at": created_at.strftime("%Y-%m-%d %H:%M:%S"),
            })
            customer_pms[cid].append(pm_id)
            pm_id += 1

    # 4. Transactions (exactly 5,000)
    transactions = []

    def add_tx(cid: int, mid: int, pmid: int, amount: float, country: str, city: str,
               ts: datetime, status: str = "COMPLETED", device_id: str | None = None):
        transactions.append({
            "customer_id": cid,
            "merchant_id": mid,
            "payment_method_id": pmid,
            "amount": f"{max(1.0, round(amount, 2)):.2f}",
            "currency": "USD",
            "tx_country": country,
            "tx_city": city,
            "ip_address": random_ip(rng),
            "device_id": device_id or customer_baselines[cid]["device_id"],
            "status": status,
            "created_at": ts.strftime("%Y-%m-%d %H:%M:%S"),
        })

    # Plant Fraud Scenario A: Unusual Spending (40 transactions)
    unusual_cids = rng.sample(range(1, 301), 40)
    for cid in unusual_cids:
        base = customer_baselines[cid]
        # Give each customer several normal transactions first so AVG/STDDEV baseline is stable
        for j in range(10):
            ts = base_time + timedelta(days=rng.randint(1, 70), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
            amt = max(10.0, rng.gauss(base["mean_spend"], base["mean_spend"] * 0.15))
            add_tx(cid, rng.randint(1, 40), rng.choice(customer_pms[cid]), amt, base["country"], base["city"], ts)
        # Now 1 huge spike (8x to 15x normal spend)
        spike_ts = base_time + timedelta(days=rng.randint(72, 88), hours=rng.randint(0, 23))
        spike_amt = base["mean_spend"] * rng.uniform(8.0, 15.0)
        add_tx(cid, rng.randint(1, 40), rng.choice(customer_pms[cid]), spike_amt, base["country"], base["city"], spike_ts)

    # Plant Fraud Scenario B: Duplicate Payments (35 pairs = 70 transactions)
    dup_cids = rng.sample(range(1, 301), 35)
    for cid in dup_cids:
        base = customer_baselines[cid]
        mid = rng.randint(1, 40)
        pmid = rng.choice(customer_pms[cid])
        amt = round(rng.uniform(45.0, 320.0), 2)
        ts1 = base_time + timedelta(days=rng.randint(5, 85), hours=rng.randint(0, 22), minutes=rng.randint(0, 50))
        ts2 = ts1 + timedelta(minutes=rng.randint(1, 7), seconds=rng.randint(5, 55))
        add_tx(cid, mid, pmid, amt, base["country"], base["city"], ts1)
        add_tx(cid, mid, pmid, amt, base["country"], base["city"], ts2)

    # Plant Fraud Scenario C: Rapid Velocity Bursts (30 bursts x 4 tx = 120 transactions)
    vel_cids = rng.sample(range(1, 301), 30)
    for cid in vel_cids:
        base = customer_baselines[cid]
        start_ts = base_time + timedelta(days=rng.randint(10, 85), hours=rng.randint(0, 22), minutes=rng.randint(0, 40))
        for k in range(4):
            ts = start_ts + timedelta(seconds=k * rng.randint(25, 70))
            amt = rng.uniform(15.0, 120.0)
            add_tx(cid, rng.randint(1, 40), rng.choice(customer_pms[cid]), amt, base["country"], base["city"], ts)

    # Plant Fraud Scenario D: Location Anomalies / Impossible Travel (45 pairs = 90 transactions)
    loc_cids = rng.sample(range(1, 301), 45)
    for cid in loc_cids:
        base = customer_baselines[cid]
        foreign_country, foreign_cities = rng.choice([c for c in COUNTRIES if c[0] != base["country"]])
        foreign_city = rng.choice(foreign_cities)
        ts_home = base_time + timedelta(days=rng.randint(10, 85), hours=rng.randint(1, 20))
        ts_foreign = ts_home + timedelta(minutes=rng.randint(15, 95))
        add_tx(cid, rng.randint(1, 40), rng.choice(customer_pms[cid]), rng.uniform(25.0, 150.0),
               base["country"], base["city"], ts_home)
        add_tx(cid, rng.randint(1, 40), rng.choice(customer_pms[cid]), rng.uniform(180.0, 950.0),
               foreign_country, foreign_city, ts_foreign, device_id=f"dev-unknown-{rng.randint(1000, 9999)}")

    # Fill remaining transactions up to exactly 5,000 with normal activity
    while len(transactions) < TOTAL_TRANSACTIONS:
        cid = rng.randint(1, 300)
        base = customer_baselines[cid]
        ts = base_time + timedelta(days=rng.randint(0, 89), hours=rng.randint(0, 23),
                               minutes=rng.randint(0, 59), seconds=rng.randint(0, 59))
        amt = max(5.0, rng.gauss(base["mean_spend"], base["mean_spend"] * 0.25))
        status = rng.choices(["COMPLETED", "DECLINED", "PENDING"], weights=[0.95, 0.03, 0.02])[0]
        add_tx(cid, rng.randint(1, 40), rng.choice(customer_pms[cid]), amt, base["country"], base["city"], ts, status=status)

    # Sort chronologically by created_at so transaction_id order matches time order
    transactions.sort(key=lambda x: x["created_at"])

    # Write CSV files
    def write_csv(filename: str, rows: list[dict]):
        path = output_dir / filename
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    write_csv("customers.csv", customers)
    write_csv("merchants.csv", merchants)
    write_csv("payment_methods.csv", payment_methods)
    write_csv("transactions.csv", transactions)

    return {
        "customers": len(customers),
        "merchants": len(merchants),
        "payment_methods": len(payment_methods),
        "transactions": len(transactions),
    }


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent
    counts = generate_all(project_root / "data")
    print("Generated synthetic dataset:", counts)
