# Git workflow

Trunk-based development uses short-lived `feat/ISSUE-description`, `fix/ISSUE-description`, `docs/ISSUE-description`, `chore/ISSUE-description`, or `refactor/ISSUE-description` branches. Conventional Commits apply. Humans merge. Agents commit or push only on owner instruction. Merges are squash only. The required checks and the ruleset for `main` are in `docs/operations/REPOSITORY_GOVERNANCE.md`.

## Assignment before a worktree

The human assigns exactly one operator and writes exactly one assignment block in the issue body. The human must authorize only one agent session across all machines. Agents never write or renew their own approval, except during the temporary autonomous mode in `docs/agents/AUTONOMOUS_MODE_2026-12-19.md`, when Cursor may run `scripts/worktrees/assign.py` under that authorization. For example (replace every example value):

````text
```skillforge-assignment
{"repository":"coumarane/skillforge-platform","issue":42,"operator":"coumarane","agent":"cursor","session":"1c05312a-846a-4084-ad2e-0e30758310c8","state":"active"}
```
````

Use a new UUID for every implementation session (`python3 -c 'import uuid; print(uuid.uuid4())'`). The operator is the exact GitHub login; the agent is a stable tool identifier. The human reviews and enters these values. The block is an authorization record, not an atomic distributed lock or cryptographic proof of its editor. Protect issue-edit access accordingly.

```sh
scripts/worktrees/check-ownership.sh 42 --operator coumarane --agent cursor --session SESSION_UUID
scripts/worktrees/new-worktree.sh 42 --operator coumarane --agent cursor --session SESSION_UUID --kind feat --description invitation-redeem
scripts/worktrees/list-worktrees.sh
```

The scripts verify origin, repository-specific API endpoint, issue identity, open state, exact assignee and assignment block. API failure denies starting or verifying ownership. No offline claims or cleanup are permitted. An already authorized session may read files offline, but must pause implementation until ownership is reverified online.

An OS `flock` and persistent reservation in the current user's private `skillforge-coordination-UID` temporary directory serialize issue claims across clones/worktrees for that OS user on one machine. Different branch descriptions cannot bypass the issue reservation. Existing local/remote-tracking issue branches also block creation. Locks do not coordinate other machines or OS users. The human must serialize cross-machine assignment and wait for the prior session to stop. No comment-based read/write operation is represented as atomic.

Creation uses local `main`, never silently fetches or resets it. Verify its approved commit before starting. Git failures retain reservations so another session cannot take over an uncertain operation. Stale reservations require human inspection of Git worktrees and the issue; never delete a lock inode with live waiters. Temporary-directory cleanup/reboot does not authorize reassignment: Git branch checks and human assignment remain required.

### Recording an assignment (owner only)

`scripts/worktrees/assign.py` writes the block where `check-ownership.sh` reads it. Agents never run it for their own issues, except during the temporary autonomous mode recorded in `docs/agents/AUTONOMOUS_MODE_2026-12-19.md` and under the sole-agent model in `docs/agents/SOLE_AGENT_MODE_2026-12-20.md`.

```sh
scripts/worktrees/assign.py 42 --agent cursor --dry-run              # show the change, write nothing
scripts/worktrees/assign.py 42 --agent cursor --replace              # supersede a stopped session
scripts/worktrees/assign.py 42 --agent claude-code --session UUID    # use a given session id
scripts/worktrees/assign.py 42 --agent cursor --release              # before remove-worktree.sh
```

It works only on `coumarane/skillforge-platform`, and checks the local origin. It refuses:

- a closed issue, a pull request or a foreign assignee;
- more than one block;
- replacing an active session without `--replace`;
- replacing while that session still has a worktree reserved on this machine;
- a body that changed between reading and writing.

It prints the previous block, this machine's reservation and any issue branches. It cannot see other machines: confirm that the previous session has stopped. A superseded block moves to a `skillforge-assignment-history` block, which the checker ignores, and a comment records the change. After writing, it re-reads the issue and validates it with the checker's own function. A session id is generated unless `--session` is given; hand it to the agent.

## Cleanup

The human first changes the matching assignment block state to `released`, after the previous session has stopped. Closed issues are allowed for released cleanup. Then:

```sh
scripts/worktrees/remove-worktree.sh 42 --operator coumarane --agent cursor --session SESSION_UUID --path ../skillforge-worktrees/feat-42-invitation-redeem
```

Removal requires the exact reserved secondary worktree, branch and session, correct repository, and no tracked, untracked or ignored changes. Clean up that environment first; ignored `.venv`, `.local`, build output and secrets are deliberately protected. Removal without a branch-deletion flag preserves the branch.

`--delete-merged-branch` additionally requires commit ancestry into local `main` before removal, then uses `git branch -d`. An upstream branch is not proof of merge into trunk. Squash/rebase merges that fail ancestry retain the branch: a human must inspect the merged PR's recorded head and current branch head and perform any separately approved branch deletion. Scripts never force-delete or infer squash equivalence.

## Runtime isolation

Use `python3 scripts/dev/environment.py start` in each worktree. A random Compose project owns its own default network, PostgreSQL and MinIO volumes, database, and private temporary directory. Generated config and ownership metadata live under ignored `.local/`; database passwords are generated and the Compose file is mode 0600.

All service host ports are allocated by Docker and bound only to loopback. `endpoints` prints PostgreSQL, Valkey, MinIO API/console, and Mailpit SMTP/web endpoints. Internal service traffic uses Compose DNS, not host mappings. Host mappings exist because the development API and frontend run on the host.

```sh
python3 scripts/dev/environment.py start
python3 scripts/dev/environment.py endpoints
python3 scripts/dev/environment.py health
python3 scripts/dev/environment.py accounts   # demo sign-in emails and this environment's password
python3 scripts/dev/environment.py serve
# Ctrl-C stops only this foreground supervisor's API, web, worker, and beat children.
python3 scripts/dev/environment.py stop
# Explicitly discard only this environment's database/object volumes:
python3 scripts/dev/environment.py cleanup
```

Install the locked API and web dependencies first (`uv sync --locked` in `apps/api`; `npm ci` in `apps/web`). `serve` migrates only its generated development database and seeds the demo organizations (Acme Engineering, plus Globex Research where `admin@acme.test` is an Interviewer, so the organization picker has something to show), linking the five staff users and the platform administrator to this environment's Keycloak accounts. The platform administrator also has a generated OTP credential: `accounts` prints its base32 secret and `otp` prints the current code. Keycloak 26.8.3 runs in development mode with a realm generated at `start`: a confidential client with S256 PKCE, a random client secret and one random password for the demo accounts, all kept only in the 0600 Compose file. Run `accounts` to see them. Dev login is off. The API and web server each inherit an already-bound ephemeral socket, so the OIDC redirect URI is known before either starts. `serve` also starts the Celery worker and beat so invitation mail reaches Mailpit. The web proxy uses that API endpoint and a per-project Next build directory. No fixed API/frontend ports are shared. Integration tests create separate Testcontainers instances and never reuse these development databases.

`stop` retains volumes for restart; `cleanup` removes only the recorded random project, its volumes, and that project's temporary directory, including files Node or Next.js wrote there. Cleanup succeeds if that directory is already gone. It refuses another project's directory and the system temp root. No global Docker prune is used. Do not copy `.local` metadata between worktrees. Stop servers before environment cleanup.

The root `docker-compose.yml` is the single fixed-port stack for everyday local development and debugging. It is driven by `scripts/dev/local.py`; see [LOCAL_DEVELOPMENT.md](../operations/LOCAL_DEVELOPMENT.md). It is not for concurrent worktree use. Local compose and isolated stacks default to `minio/minio@sha256:a1ea29fa28355559ef137d71fc570e508a214ec84ff8083e39bc5428980b015e`, a digest that can still be pulled anonymously. Official `minio/minio` tags are no longer anonymously pullable. `SKILLFORGE_DEV_MINIO_IMAGE` permits an explicit operator-selected image override for isolated stacks. Integration tests use a Chainguard MinIO digest with tmpfs `/data`.

## Review and handover

Use the pull request and handover templates. Independent review is required for security-sensitive changes. GitHub Issues remain authoritative for task status. Local locks store only reservation identity, not task progress. No merge or remote administration is performed by these scripts.

This remediation is an owner-authorized exception to normal issue/worktree startup: pending uncommitted foundation files were preserved in place on `fix/review-001-collaboration-foundation`. No issue number was invented and no remote issue was created.
