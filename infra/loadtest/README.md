# Load smoke (S6-08)

Not a capacity test: a smoke that proves staging survives a pilot-sized burst (50 browsing users and
5 shops on their dashboards for ~3 minutes) with p95 < 800 ms and < 1 % errors.

```sh
k6 run -e BASE_URL=https://<staging>/v1 infra/loadtest/k6-smoke.js
k6 run -e BASE_URL=https://<staging>/v1 -e SHOP_TOKEN=<jwt> -e SHOP_ID=<uuid> infra/loadtest/k6-smoke.js
```

Use a staging shop with a few tickets. Never point it at production. Record the numbers in the
sprint report; a failed threshold blocks the pilot go-live checklist item "staging load smoke".
