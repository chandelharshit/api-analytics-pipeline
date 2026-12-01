#!/usr/bin/env bash
# Quick smoke test: hits every endpoint a few times, then shows the last log lines.
# Run from the log-generator-service folder while the app is running.
# (On Windows, run it in Git Bash.)

BASE=http://localhost:8080/api

for i in 1 2 3 4 5; do
  curl -s -o /dev/null -w "products   -> %{http_code}\n" -H "X-User-Id: u_10$i" "$BASE/products"
  curl -s -o /dev/null -w "users/$i    -> %{http_code}\n" -H "X-User-Id: u_10$i" "$BASE/users/$i"
  curl -s -o /dev/null -w "orders     -> %{http_code}\n" -H "X-User-Id: u_10$i" -X POST "$BASE/orders"
  curl -s -o /dev/null -w "payments   -> %{http_code}\n" -H "X-User-Id: u_10$i" -X POST "$BASE/payments"
  curl -s -o /dev/null -w "search     -> %{http_code}\n" -H "X-User-Id: u_10$i" "$BASE/search?q=phone"
done

# Unknown route -> should be logged as endpoint "UNMATCHED" with status 404
curl -s -o /dev/null -w "unknown    -> %{http_code}\n" "$BASE/does-not-exist"

echo
echo "Last 5 log lines:"
tail -n 5 logs/api-logs.json
