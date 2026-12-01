"""
validate_logs.py - quick sanity check for any API log file before uploading to Databricks.

Works on both:
    data/history_logs.json.gz            (Python backfill)
    ../log-generator-service/logs/api-logs.json   (live Spring Boot logs)

Checks:
    - row count and the expected 7-field schema
    - time range (first/last timestamp)
    - endpoint mix, error rate and median latency per endpoint
    - dirty data: duplicate requestIds, null userIds, bad timestamps, negative latency
    - optional: compare against a JMeter results.jtl count (no data lost?)

Usage:
    python validate_logs.py data/history_logs.json.gz
    python validate_logs.py ../log-generator-service/logs/api-logs.json --jtl ../jmeter/results.jtl
"""

import argparse
import gzip
import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

EXPECTED_FIELDS = {"timestamp", "requestId", "method", "endpoint", "status", "latencyMs", "userId"}


def open_any(path: Path):
    return gzip.open(path, "rt", encoding="utf-8") if path.suffix == ".gz" else open(path, encoding="utf-8")


def parse_ts(value):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def validate(path: Path):
    rows = 0
    schema_errors = 0
    unparseable = 0
    request_ids = Counter()
    null_users = 0
    bad_ts = 0
    negative_latency = 0
    first_ts = last_ts = None
    per_endpoint = defaultdict(lambda: {"count": 0, "errors": 0, "latencies": []})

    with open_any(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows += 1
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                unparseable += 1
                continue

            if set(rec) != EXPECTED_FIELDS:
                schema_errors += 1

            request_ids[rec.get("requestId")] += 1
            if rec.get("userId") is None:
                null_users += 1

            ts = parse_ts(rec.get("timestamp"))
            if ts is None:
                bad_ts += 1
            else:
                first_ts = ts if first_ts is None or ts < first_ts else first_ts
                last_ts = ts if last_ts is None or ts > last_ts else last_ts

            latency = rec.get("latencyMs", 0)
            if latency < 0:
                negative_latency += 1

            ep = per_endpoint[rec.get("endpoint")]
            ep["count"] += 1
            if rec.get("status", 0) >= 400:
                ep["errors"] += 1
            if latency >= 0 and len(ep["latencies"]) < 200_000:  # cap memory
                ep["latencies"].append(latency)

    duplicates = sum(c - 1 for c in request_ids.values() if c > 1)

    print(f"File: {path}")
    print(f"Rows: {rows:,}   unparseable: {unparseable}   schema mismatches: {schema_errors}")
    print(f"Time range (UTC): {first_ts} -> {last_ts}")
    print(f"\n{'endpoint':<18}{'count':>10}{'share':>8}{'error%':>8}{'p50 ms':>8}{'p95 ms':>8}")
    for name, ep in sorted(per_endpoint.items(), key=lambda kv: -kv[1]["count"]):
        lat = sorted(ep["latencies"])
        p50 = lat[len(lat) // 2] if lat else 0
        p95 = lat[int(len(lat) * 0.95)] if lat else 0
        print(f"{str(name):<18}{ep['count']:>10,}{ep['count'] / rows:>8.1%}"
              f"{ep['errors'] / ep['count']:>8.1%}{p50:>8}{p95:>8}")
    print("\nDirty data:")
    print(f"  duplicate requestIds : {duplicates:,}")
    print(f"  null userIds         : {null_users:,}")
    print(f"  bad timestamps       : {bad_ts:,}")
    print(f"  negative latency     : {negative_latency:,}")
    return rows


def count_jtl(path: Path) -> int:
    """JMeter CSV results: one header line + one line per sample."""
    with open(path, encoding="utf-8") as f:
        return sum(1 for _ in f) - 1


def main():
    parser = argparse.ArgumentParser(description="Validate API log files")
    parser.add_argument("logfile", type=Path)
    parser.add_argument("--jtl", type=Path, help="JMeter results.jtl to cross-check the row count")
    args = parser.parse_args()

    rows = validate(args.logfile)

    if args.jtl:
        jtl_rows = count_jtl(args.jtl)
        diff = rows - jtl_rows
        print(f"\nCompleteness check: JMeter sent {jtl_rows:,} requests, log has {rows:,} lines "
              f"(difference {diff:+,})")
        print("  OK - no data lost" if abs(diff) <= max(1, jtl_rows // 1000)
              else "  WARNING - counts don't match, investigate before ingesting")


if __name__ == "__main__":
    main()
