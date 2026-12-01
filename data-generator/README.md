# data-generator

Two scripts, both plain Python 3.9+ with no dependencies to install.

## generate_history.py

Creates 30 days of historical API logs in the same schema as the Spring Boot app.

```bash
python generate_history.py
```

Output:
- `data/history_logs.json.gz`: about 1M lines, about 35 MB (Spark reads `.gz` directly)
- `data/incidents_ground_truth.json`: the 3 planted incidents, used to verify anomaly detection

Options: `--rows`, `--days`, `--end-date YYYY-MM-DD` (last IST day, default yesterday), `--seed`, `--out`.

What's built in:

| Feature | Detail |
|---|---|
| Traffic shape | Night low; peaks 10 AM–1 PM and 7–10 PM IST; weekends 25% busier |
| Endpoint mix | products 35%, search 25%, users 20%, orders 12%, payments 8% |
| Latency | Log-normal per endpoint; 5% search spikes of 2–4 s |
| Users | 5,000 users with Zipf-like activity (a few power users) |
| Incidents | Day 12 payments outage, Day 20 search slowdown, Day 25 orders bad deploy |
| Dirty data | about 0.5% duplicates, 0.2% null userId, 0.05% bad timestamp or negative latency |

## validate_logs.py

Sanity check for any log file before uploading: row count, schema, time range, endpoint mix, error rate, p50/p95 latency, dirty-data counts. With `--jtl`, it also compares against JMeter's request count.

```bash
python validate_logs.py data/history_logs.json.gz
python validate_logs.py ../log-generator-service/logs/api-logs.json --jtl ../jmeter/results.jtl
```
