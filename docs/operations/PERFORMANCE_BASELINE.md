# Performance baseline

This is a local single-user latency baseline for Phase 1 hot paths. It is not a production capacity claim and not a load test.

## Method

`scripts/dev/perf_baseline.py` runs against a stack started with `python3.13 scripts/dev/environment.py start` and `serve`:

```sh
python3.13 scripts/dev/perf_baseline.py --api http://127.0.0.1:API_PORT --web http://127.0.0.1:WEB_PORT
```

- Staff sign in through the real Keycloak form (author, recruiter, interviewer). Candidates redeem invitation tokens, which the API returns only when `SKILLFORGE_ENV=local`.
- The script publishes a scenario challenge, opens an event and invites `--attempts` candidates (default 10). Invitation redemption is limited to 10 a minute per IP, so the script waits between batches.
- Requests are sequential from one client, directly to the API, after three warm-up reads. Each run writes JSON to `.local/perf/`, which git ignores.
- Read paths are judged against SRS NFR-PERF-001 (p95 under 300 ms for ordinary CRUD reads). The script exits 1 if a read path is over it. Writes have no SRS target; they are shown against the same figure, marked `reference`.
- NFR-PERF-002 (objective evaluation under 5 s) is not measured here: the scenario item is scored by a person.

## Results, 2026-12-20

Apple M1 Pro, 16 GB, Docker Desktop, main at `811c1a1`. Two consecutive runs:

| Path | Kind | Samples | p50 ms (run 1 / 2) | p95 ms (run 1 / 2) | Result |
| --- | --- | --- | --- | --- | --- |
| `GET /me` (session check) | read | 50 | 14.3 / 11.8 | 16.8 / 15.9 | pass |
| `GET /candidates` | read | 50 | 10.9 / 8.7 | 14.2 / 17.8 | pass |
| `GET /attempts/{id}` (candidate) | read | 50 | 8.8 / 11.0 | 13.4 / 13.3 | pass |
| `PUT …/draft` | write | 50 | 12.2 / 13.6 | 18.4 / 18.0 | reference |
| `POST /attempts/{id}:submit` | write | 10 | 20.3 / 20.1 | 32.1 / 24.2 | reference |
| `POST /manual-reviews` | write | 10 | 29.5 / 27.5 | 36.9 / 34.7 | reference |

With 10 samples, p95 is the maximum. The seeded organization holds few candidates, so the candidate list is small. These numbers say nothing about concurrency, large tenants or production hardware.
