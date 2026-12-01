"""
generate_history.py - 30-day historical API log backfill.

Produces logs with EXACTLY the same JSON schema as the Spring Boot log-generator-service:
    {"timestamp": "...Z", "requestId": "...", "method": "...", "endpoint": "...",
     "status": 200, "latencyMs": 45, "userId": "u_1042"}

Why we need it:
    JMeter only runs ~10 minutes, so live logs can't show hourly/daily trends.
    This script creates 30 days of realistic history. Live JMeter logs (today) are
    loaded later as an incremental batch (Delta MERGE in Phase 4).

Realism built in:
    1. Traffic shape  - quiet nights, peaks 10AM-1PM and 7-10PM IST, busier weekends
    2. Endpoint mix   - products 35%, search 25%, users 20%, orders 12%, payments 8%
    3. Latency        - log-normal per endpoint (long tail, like real systems) + search spikes
    4. Users          - 5,000 users, a few "power users" make most requests
    5. Incidents      - 3 planted problems = ground truth for anomaly detection
    6. Dirty data     - ~1% duplicates / null userIds / broken rows for the Silver layer to clean

Usage (Python 3.9+, standard library only):
    python generate_history.py                       # 1M rows -> data/history_logs.json.gz
    python generate_history.py --rows 100000         # smaller test run
    python generate_history.py --end-date 2026-12-01 # history ends on this IST date
"""

import argparse
import gzip
import json
import math
import random
import uuid
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
UTC = timezone.utc

# --------------------------------------------------------------------------------------
# 1. Traffic shape: relative request volume per IST hour (0 = midnight)
#    Low at night, morning peak 10-13, evening peak 19-22.
# --------------------------------------------------------------------------------------
HOUR_WEIGHTS = [
    0.20, 0.12, 0.08, 0.06, 0.06, 0.10,   # 00-05  night
    0.25, 0.45, 0.70, 0.90, 1.30, 1.50,   # 06-11  morning ramp-up, peak starts 10
    1.45, 1.20, 0.95, 0.90, 0.95, 1.05,   # 12-17  lunch peak, afternoon
    1.20, 1.55, 1.80, 1.70, 1.10, 0.50,   # 18-23  evening peak 19-22
]
WEEKEND_FACTOR = 1.25  # Sat/Sun busier for an e-commerce site

# --------------------------------------------------------------------------------------
# 2. Endpoints - same names, methods, success codes and failure codes as the Spring Boot app.
#    median_ms / sigma define a log-normal latency distribution.
# --------------------------------------------------------------------------------------
ENDPOINTS = {
    #  pattern              method  share  median_ms sigma  ok   fail_rate fail_status
    "/api/products":      ("GET",  0.35,   45,      0.35,  200, 0.01,     500),
    "/api/search":        ("GET",  0.25,   70,      0.35,  200, 0.02,     503),
    "/api/users/{id}":    ("GET",  0.20,   60,      0.35,  200, 0.05,     404),
    "/api/orders":        ("POST", 0.12,   180,     0.35,  201, 0.04,     400),
    "/api/payments":      ("POST", 0.08,   700,     0.45,  200, 0.08,     500),
}
SEARCH_SPIKE_CHANCE = 0.05          # same as BehaviorSimulator: 5% of searches take 2-4 s
SEARCH_SPIKE_RANGE_MS = (2000, 4000)

NUM_USERS = 5000

# Dirty-data rates (applied on purpose - real logs are messy)
DUPLICATE_RATE = 0.005   # same line written twice (log shipper retry)
NULL_USER_RATE = 0.002   # userId missing
BROKEN_ROW_RATE = 0.0005 # bad timestamp or negative latency


def build_incidents(start_day: date):
    """
    3 planted incidents (IST windows). Phase 4 anomaly detection MUST find these.
    Day numbers are 1-based from the first day of history.
    """
    def window(day_no, start_hour, end_hour):
        d = start_day + timedelta(days=day_no - 1)
        return (datetime(d.year, d.month, d.day, start_hour, tzinfo=IST),
                datetime(d.year, d.month, d.day, end_hour, tzinfo=IST))

    return [
        {
            "name": "payments_outage",
            "description": "Payment gateway outage: payments error rate jumps to 40%",
            "endpoint": "/api/payments",
            "window": window(12, 14, 16),
            "fail_rate": 0.40, "fail_status": 500, "latency_multiplier": 1.5,
        },
        {
            "name": "search_slowdown",
            "description": "Search DB slowdown: search latency 3x",
            "endpoint": "/api/search",
            "window": window(20, 19, 23),
            "fail_rate": None, "fail_status": None, "latency_multiplier": 3.0,
        },
        {
            "name": "orders_bad_deploy",
            "description": "Bad deploy: orders returns 400 for 30% of requests",
            "endpoint": "/api/orders",
            "window": window(25, 10, 17),
            "fail_rate": 0.30, "fail_status": 400, "latency_multiplier": 1.0,
        },
    ]


def active_incident(incidents, endpoint, ts):
    for inc in incidents:
        start, end = inc["window"]
        if inc["endpoint"] == endpoint and start <= ts < end:
            return inc
    return None


def iso_millis(ts: datetime) -> str:
    """2026-12-02T14:05:31.512Z - same style as Java Instant.toString() truncated to millis."""
    return ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{ts.microsecond // 1000:03d}Z"


def generate(rows: int, days: int, end_day: date, seed: int, out_path: Path):
    rng = random.Random(seed)  # seeded -> same data every run (reproducible)

    start_day = end_day - timedelta(days=days - 1)
    incidents = build_incidents(start_day)

    # ---- Buckets: one per (day, IST hour), weighted by traffic shape --------------------
    buckets, weights = [], []
    for d in range(days):
        day = start_day + timedelta(days=d)
        day_factor = WEEKEND_FACTOR if day.weekday() >= 5 else 1.0
        # small day-to-day noise so no two days look identical
        noise = rng.uniform(0.9, 1.1)
        for hour in range(24):
            buckets.append(datetime(day.year, day.month, day.day, hour, tzinfo=IST))
            weights.append(HOUR_WEIGHTS[hour] * day_factor * noise)

    # How many requests fall in each hour bucket
    bucket_counts = Counter(rng.choices(range(len(buckets)), weights=weights, k=rows))

    # ---- Endpoint and user pickers ------------------------------------------------------
    endpoint_names = list(ENDPOINTS)
    endpoint_cum = []
    total = 0.0
    for name in endpoint_names:
        total += ENDPOINTS[name][1]
        endpoint_cum.append(total)

    # Zipf-like popularity: user u_1 is most active, u_5000 least
    user_ids = [f"u_{i}" for i in range(1, NUM_USERS + 1)]
    user_cum, total = [], 0.0
    for rank in range(1, NUM_USERS + 1):
        total += 1.0 / (rank ** 0.8)
        user_cum.append(total)

    stats = Counter()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with gzip.open(out_path, "wt", encoding="utf-8") as f:
        for b_idx in range(len(buckets)):
            n = bucket_counts.get(b_idx, 0)
            if n == 0:
                continue
            bucket_start = buckets[b_idx]
            # random offsets inside the hour, sorted -> file is in time order like real logs
            offsets_ms = sorted(rng.randrange(3_600_000) for _ in range(n))

            for off in offsets_ms:
                ts = bucket_start + timedelta(milliseconds=off)
                endpoint = rng.choices(endpoint_names, cum_weights=endpoint_cum)[0]
                method, _, median, sigma, ok_status, fail_rate, fail_status = ENDPOINTS[endpoint]

                # ---- latency: log-normal around the endpoint's median --------------------
                latency = rng.lognormvariate(math.log(median), sigma)
                if endpoint == "/api/search" and rng.random() < SEARCH_SPIKE_CHANCE:
                    latency = rng.uniform(*SEARCH_SPIKE_RANGE_MS)

                # ---- incidents override normal behaviour ---------------------------------
                inc = active_incident(incidents, endpoint, ts)
                if inc:
                    latency *= inc["latency_multiplier"]
                    if inc["fail_rate"] is not None:
                        fail_rate, fail_status = inc["fail_rate"], inc["fail_status"]
                    stats[f"incident:{inc['name']}"] += 1

                status = fail_status if rng.random() < fail_rate else ok_status

                user = user_ids[rng.choices(range(NUM_USERS), cum_weights=user_cum)[0]]
                if rng.random() < NULL_USER_RATE:
                    user = None
                    stats["dirty:null_userId"] += 1

                record = {
                    "timestamp": iso_millis(ts),
                    "requestId": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
                    "method": method,
                    "endpoint": endpoint,
                    "status": status,
                    "latencyMs": max(1, int(round(latency))),
                    "userId": user,
                }

                # ---- broken rows: bad timestamp or negative latency ----------------------
                if rng.random() < BROKEN_ROW_RATE:
                    if rng.random() < 0.5:
                        record["timestamp"] = "not-a-timestamp"
                        stats["dirty:bad_timestamp"] += 1
                    else:
                        record["latencyMs"] = -record["latencyMs"]
                        stats["dirty:negative_latency"] += 1

                line = json.dumps(record, separators=(",", ":"))
                f.write(line + "\n")
                stats["lines"] += 1
                stats[f"endpoint:{endpoint}"] += 1
                if status >= 400:
                    stats["errors"] += 1

                # ---- duplicates: same line written again (log shipper retry) -------------
                if rng.random() < DUPLICATE_RATE:
                    f.write(line + "\n")
                    stats["lines"] += 1
                    stats["dirty:duplicate"] += 1

    write_ground_truth(incidents, out_path.parent / "incidents_ground_truth.json")
    return start_day, stats


def write_ground_truth(incidents, path: Path):
    """Saves incident windows (IST + UTC) so the pipeline's anomaly output can be checked."""
    truth = []
    for inc in incidents:
        start, end = inc["window"]
        truth.append({
            "name": inc["name"],
            "description": inc["description"],
            "endpoint": inc["endpoint"],
            "start_ist": start.isoformat(),
            "end_ist": end.isoformat(),
            "start_utc": start.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "end_utc": end.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        })
    path.write_text(json.dumps(truth, indent=2), encoding="utf-8")


def main():
    yesterday_ist = (datetime.now(IST) - timedelta(days=1)).date()

    parser = argparse.ArgumentParser(description="Generate 30-day historical API logs")
    parser.add_argument("--rows", type=int, default=1_000_000, help="unique requests to generate")
    parser.add_argument("--days", type=int, default=30, help="days of history")
    parser.add_argument("--end-date", type=date.fromisoformat, default=yesterday_ist,
                        help="last day of history (IST), default: yesterday")
    parser.add_argument("--seed", type=int, default=42, help="random seed (reproducible output)")
    parser.add_argument("--out", type=Path, default=Path("data/history_logs.json.gz"))
    args = parser.parse_args()

    start = datetime.now()
    start_day, stats = generate(args.rows, args.days, args.end_date, args.seed, args.out)
    secs = (datetime.now() - start).total_seconds()

    print(f"Done in {secs:.1f}s -> {args.out}")
    print(f"History: {start_day} to {args.end_date} (IST), {args.days} days")
    print(f"Lines written: {stats['lines']:,}  (errors: {stats['errors']:,})")
    print("\nEndpoint mix:")
    for key in sorted(k for k in stats if k.startswith("endpoint:")):
        print(f"  {key[9:]:<18} {stats[key]:>9,}")
    print("\nPlanted incidents (requests affected):")
    for key in sorted(k for k in stats if k.startswith("incident:")):
        print(f"  {key[9:]:<18} {stats[key]:>9,}")
    print("\nDirty data (for Silver layer to clean):")
    for key in sorted(k for k in stats if k.startswith("dirty:")):
        print(f"  {key[6:]:<18} {stats[key]:>9,}")
    print(f"\nGround truth -> {args.out.parent / 'incidents_ground_truth.json'}")


if __name__ == "__main__":
    main()
