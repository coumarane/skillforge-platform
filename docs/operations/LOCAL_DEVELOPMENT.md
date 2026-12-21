# Run SkillForge locally

Docker runs only the infrastructure, on fixed ports. You run the API, the worker and the web app yourself, from a terminal or from the VS Code debugger. Every account uses the same password every time.

## 1. Prerequisites (once)

- Docker Desktop
- Python 3.13 and [`uv`](https://docs.astral.sh/uv/)
- Node.js 22 or later

```sh
cd apps/api && uv sync --locked && cd ../web && npm ci && cd ../..
```

## 2. Your password and your own account (optional, once)

Create `~/.config/skillforge/dev-accounts.json`. It must be outside the repository, so it is never committed:

```json
{"password": "choose-a-password", "administrator": {"email": "you@example.com", "name": "Your Name"}}
```

- The password applies to every local account. Without the file, it is `skillforge-local`.
- Your account becomes Organization Administrator of Acme.
- After editing the file, run `local.py up` again.

## 3. Start the infrastructure

```sh
python3.13 scripts/dev/local.py up
```

This command:

- writes `apps/api/.env` and a Keycloak realm in `.local/dev/` (both ignored by git);
- starts the containers;
- applies the database migrations;
- creates the demo organizations and accounts.

It is safe to run again; your data is kept.

## 4. Run the application

Use one of these two ways.

**A. One terminal:**

```sh
python3.13 scripts/dev/local.py run      # Ctrl-C stops everything
```

**B. VS Code debugger:** open the Run and Debug view, then choose **SkillForge: all (API, worker, beat, web)**. You can also start a single configuration, such as **API (FastAPI :8000)** or **Worker (Celery)**, and set breakpoints in `apps/api/src`. The worker runs with `--pool=solo`, so its breakpoints work too.

Then open **http://localhost:3000** and choose **Continue to sign in**. Use `localhost`, not `127.0.0.1`: the sign-in callback is registered for `localhost`.

## 5. Accounts

`python3.13 scripts/dev/local.py accounts` prints them all.

| Account | Role |
| --- | --- |
| your address from step 2 | Organization Administrator in Acme |
| `admin@acme.test` | Organization Administrator in Acme, Interviewer in Globex |
| `author@acme.test` | Challenge Author |
| `recruiter@acme.test` | Recruiter |
| `interviewer@acme.test` | Interviewer |
| `auditor@acme.test` | Auditor |
| `platform@skillforge.test` | Platform Administrator; also needs a one-time code (`local.py otp`, or add the secret that `accounts` prints to an authenticator app) |

## 6. Fixed ports

| Service | Address |
| --- | --- |
| Web | http://localhost:3000 |
| API | http://127.0.0.1:8000 (`/health`, `/docs`) |
| Keycloak | http://localhost:8080 (admin console: `admin` / `admin`) |
| Mailpit, for invitation mail | http://localhost:8025 (SMTP 1025) |
| MinIO console | http://localhost:9001 (`skillforge` / `skillforge-local`; S3 API on 9000) |
| PostgreSQL | `127.0.0.1:5433`, user `skillforge`, password `skillforge`, database `skillforge` |
| Valkey | `127.0.0.1:6379` |

All of them listen on 127.0.0.1 only. These credentials are for this local stack only.

## 7. Stop and reset

```sh
python3.13 scripts/dev/local.py down     # stop the containers; data is kept
python3.13 scripts/dev/local.py reset    # also delete this stack's data (volumes skillforge-local_pg, skillforge-local_objects)
```

After a reset, run `up` again for a fresh database with the same accounts.

## Notes

- Candidate code execution is off.
- To run tests, see [TESTING_STRATEGY.md](TESTING_STRATEGY.md). The integration tests use their own disposable database, not this one.
- **Isolated stacks:** the per-worktree stacks (`scripts/dev/environment.py`) and the UAT environment (`scripts/dev/uat.py`) are separate. They use random ports and can run next to this stack.
- **Port conflicts:** if a port is taken, stop whatever is using it. `lsof -nP -iTCP:8000 -sTCP:LISTEN` shows the process.
