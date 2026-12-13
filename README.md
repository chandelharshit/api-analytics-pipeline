# API Performance Analytics Pipeline

An end-to-end data pipeline on **Databricks** that processes **1.3M+ API request logs** through a **Medallion architecture** (Bronze → Silver → Gold), runs as a scheduled **Databricks Job**, and feeds an **AI/BI dashboard** showing latency, error rates and traffic patterns.

**Stack:** Python · PySpark · Spark SQL · Databricks (Serverless, Unity Catalog, Jobs, AI/BI Dashboards) · Delta Lake · Spring Boot · JMeter

![Dashboard](dashboard/jobs.png)



![Dashboard](dashboard/dashboard.png)

---

## Architecture

```mermaid
flowchart LR
    A[Spring Boot API<br/>+ JMeter load test] -->|JSON Lines| V[(Unity Catalog Volume<br/>raw/landing)]
    P[Python generator<br/>30-day history] -->|JSON .gz| V
    V --> B[Bronze<br/>raw + lineage]
    B --> S[Silver<br/>typed, cleaned, deduplicated]
    S --> G[Gold<br/>3 KPI tables]
    G --> D[AI/BI Dashboard]
```

**Orchestration:** a Databricks Job with 3 dependent notebook tasks on Serverless compute, `bronze → silver → gold`, scheduled daily. If a task fails, the downstream tasks don't run. One full run takes about 1 min 20 s.

![Job run](dashboard/job.png)

## Data sources

| Source | Rows | What it is |
|---|---|---|
| `data-generator/` (Python) | ~1M | 30 days of history: IST peak hours, a slow `/api/payments` endpoint, 3 planted incidents, planted dirty data (duplicates, bad timestamps, negative latency, null users) |
| `log-generator-service/` (Spring Boot) + `jmeter/` | ~300K | Real request logs from a load test, one JSON line per request via a Logback JSON encoder |

Each log line: `timestamp, requestId, method, endpoint, status, latencyMs, userId`

## Pipeline

| Layer | Notebook | What it does | Table(s) |
|---|---|---|---|
| Bronze | `01_bronze` | Reads every JSON / JSON.gz file in the landing volume and adds `ingestion_time` and `source_file` (lineage). Full refresh. | `bronze_api_logs` |
| Silver | `02_silver` | Casts types with `try_cast` (safe under ANSI mode), normalises text, converts to IST, removes invalid rows and duplicate `requestId`s, adds `event_date`, `event_hour`, `is_error`. Fails the job if Silver is empty. | `silver_api_logs` |
| Gold | `03_gold` | SQL aggregates for the dashboard | `gold_endpoint_latency`, `gold_hourly_traffic`, `gold_daily_summary` |

All tables are managed **Delta** tables in Unity Catalog (`workspace.api_analytics`).

### Data quality result

| Bronze rows | Silver rows | Removed (duplicates + invalid) |
|---|---|---|
| 1,301,117 | 1,295,636 | 5,481 (0.42%) |

## Findings

- **`/api/payments` is the bottleneck:** p95 latency of about **1,450 ms**, about 3.5× the next-slowest endpoint (`/api/search`, about 400 ms) and over 10× `/api/products` and `/api/users/{id}`.
- **`/api/payments` is also the most error-prone:** about **8%** of requests return 5xx, against about 2% for search and below 1% elsewhere.
- **Two daily traffic peaks (IST):** **10 AM–1 PM** (highest at 11 AM) and **7–10 PM** (highest at 8 PM, about 3K requests/hour), with almost no traffic from 1–5 AM.
- **Steady load of about 30–40K requests/day.** The Dec 2 spike (about 296K) is the JMeter load test, so it's excluded from the hourly pattern chart.

## Design decisions

- **Bronze stays raw.** All cleaning happens in Silver, so a rule can be changed and Silver rebuilt from Bronze without re-ingesting.
- **`try_cast` / `try_to_timestamp`:** Serverless runs in ANSI mode, where a bad value would crash a plain cast. Bad values become NULL and are filtered out.
- **Logs stored in UTC, analysed in IST:** the session time zone is set to `Asia/Kolkata`, so hourly and daily metrics match local user behaviour.
- **Gold is a full rebuild:** metrics like p95 and distinct users aren't additive, and the Gold tables are small.

## Roadmap (v2)

- **Incremental ingestion** with Auto Loader (checkpointed, processes only new files) instead of a full refresh
- **`MERGE INTO` on `request_id`** for idempotent, deduplicated incremental loads into Silver
- **Quarantine table** for rejected rows, with the failure reason
- **Data-quality gate** (reconciliation, uniqueness, null and range checks) between Silver and Gold
- **Anomaly detection** (error rate > 3× the endpoint's baseline, using window functions)

## How to run

1. Generate data: run `data-generator/generate_history.py`. Start `log-generator-service` and run `jmeter/api-load-test.jmx`.
2. In Databricks Free Edition, import `notebooks/` and run cells 1–2 of `01_bronze` to create the schema and volume.
3. Upload `history_logs.json.gz` and `api-logs.json` to `workspace.api_analytics.raw/landing`.
4. Run `01_bronze` → `02_silver` → `03_gold`, or create a Job with these 3 tasks in that order.
5. Build an AI/BI dashboard on the 3 Gold tables.

## Repository structure

```
api-analytics-pipeline/
├── log-generator-service/   # Spring Boot app producing JSON access logs
├── data-generator/          # Python 30-day history generator + validator
├── jmeter/                  # Load test plan
├── notebooks/               # 01_bronze, 02_silver, 03_gold (Databricks)
├── dashboard/               # dashboard.png, job.png
└── README.md
```
