# JMeter load test

Generates the live log batch (about 200K requests) from `log-generator-service`.

## Run

1. Start the Spring Boot app (`mvn spring-boot:run` in `log-generator-service`).
2. Delete the smoke-test logs so the batch only contains load-test traffic:
   `log-generator-service/logs/api-logs.json`
3. From this folder, run JMeter in non-GUI mode:

```bash
jmeter -n -t api-load-test.jmx -l results.jtl
```

Default: 100 users for 10 minutes. For a quick 2-minute check first:

```bash
jmeter -n -t api-load-test.jmx -l results.jtl -Jthreads=20 -Jduration=120
```

4. Check nothing was lost (from `data-generator`):

```bash
python validate_logs.py ../log-generator-service/logs/api-logs.json --jtl ../jmeter/results.jtl
```

## Traffic mix

| Endpoint | Share |
|---|---|
| `GET /api/products` | 35% |
| `GET /api/search?q=itemN` | 25% |
| `GET /api/users/{random id}` | 20% |
| `POST /api/orders` | 12% |
| `POST /api/payments` | 8% |

Every request sends `X-User-Id: u_1` to `u_5000`, the same ID format as the historical data.

## Notes

- If the log file rolls over at 100 MB, you'll get extra files named `api-logs-<date>.N.json`. Upload all of them.
- Many 4xx/5xx responses in JMeter's summary are expected. The app fails on purpose.
