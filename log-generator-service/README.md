# log-generator-service

A fake e-commerce API that produces realistic JSON access logs for the API Performance Analytics Pipeline. It has no database and no business logic. The access logs are its only output.

## Endpoints

| Endpoint | Latency | Failure |
|---|---|---|
| `GET /api/products` | 20–80 ms | 1% → 500 |
| `GET /api/users/{id}` | 30–100 ms | 5% → 404 |
| `POST /api/orders` | 100–300 ms | 4% → 400 |
| `POST /api/payments` | 300–1500 ms | 8% → 500 |
| `GET /api/search` | 40–120 ms, 5% spikes of 2–4 s | 2% → 503 |

## Log format

One JSON object per line in `logs/api-logs.json`:

```json
{"timestamp":"2026-12-02T14:05:31.512Z","requestId":"a1f3c9e2-...","method":"POST","endpoint":"/api/payments","status":500,"latencyMs":1240,"userId":"u_1042"}
```

- `endpoint` is the route pattern (`/api/users/{id}`), not the raw URL, so grouping by endpoint works.
- `userId` comes from the `X-User-Id` header and defaults to `anonymous`.
- Unknown routes are logged as `UNMATCHED`.

## Run

Requires Java 21 and Maven.

```bash
mvn spring-boot:run
```

Then, in a second terminal:

```bash
bash test-requests.sh
```

## Design notes

- **Logging in a servlet filter** (`OncePerRequestFilter`): every request is logged in one place, including failed ones, because the log call sits in a `finally` block.
- **Separate logger (`API_ACCESS`)**: access logs go only to the JSON file; the console keeps normal Spring output.
- **Virtual threads (Java 21)**: simulated latency uses `Thread.sleep()`, and virtual threads let the app handle high concurrency during load tests.
