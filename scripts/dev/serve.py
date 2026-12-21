"""Foreground process owner: Ctrl-C terminates only these child processes."""

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB_SKIP = {".next", "tsconfig.tsbuildinfo"}


def prepare_web_copy(project):
    """Give each environment a private copy of apps/web.

    Next rewrites next-env.d.ts/tsconfig.json at startup and holds one dev lock per
    directory, so concurrent environments cannot share apps/web. Symlinked source
    directories make the Next 16 dev server hang, so the copy is real: a
    copy-on-write clone where the filesystem supports it. It is refreshed on every
    start; restart the server to pick up source edits.
    """
    if not project or "/" in project or project.startswith("."):
        raise ValueError("unsafe environment project name")
    web_dir = ROOT / ".local" / project / "web"
    if web_dir.exists():
        shutil.rmtree(web_dir)
    web_dir.mkdir(parents=True)
    clone = ["cp", "-c", "-R"] if sys.platform == "darwin" else ["cp", "-R", "--reflink=auto"]
    sources = [str(p) for p in sorted((ROOT / "apps/web").iterdir()) if p.name not in WEB_SKIP]
    subprocess.run([*clone, *sources, str(web_dir)], check=True)
    return web_dir


def serve(state, endpoints):
    env = os.environ.copy()
    compose = json.loads(Path(state["compose"]).read_text())["services"]
    config = compose["postgres"]["environment"]
    minio = compose["minio"]["environment"]
    address = endpoints["postgres:5432"]
    app_password = secrets.token_hex(24)
    smtp_host, smtp_port = endpoints["mailpit:1025"].rsplit(":", 1)
    if smtp_host in {"0.0.0.0", "::", "[::]"}:
        smtp_host = "127.0.0.1"
    env.update(
        MIGRATION_DATABASE_URL=f"postgresql+psycopg://skillforge:{config['POSTGRES_PASSWORD']}@{address}/{config['POSTGRES_DB']}",
        DATABASE_URL=f"postgresql+psycopg://skillforge_app:{app_password}@{address}/{config['POSTGRES_DB']}",
        SKILLFORGE_APP_DB_PASSWORD=app_password,
        REDIS_URL="redis://" + endpoints["valkey:6379"] + "/0",
        SKILLFORGE_S3_ENDPOINT="http://" + endpoints["minio:9000"],
        SKILLFORGE_S3_ACCESS_KEY=minio["MINIO_ROOT_USER"],
        SKILLFORGE_S3_SECRET_KEY=minio["MINIO_ROOT_PASSWORD"],
        SKILLFORGE_SMTP_HOST=smtp_host,
        SKILLFORGE_SMTP_PORT=smtp_port,
        SKILLFORGE_SESSION_SECRET=env.get("SKILLFORGE_SESSION_SECRET") or secrets.token_hex(24),
        SKILLFORGE_EXECUTION_ENABLED="false",
        TMPDIR=state["temporary"],
    )
    # The erasure ledger lives in its own database, which a restore of the application database leaves alone (#248).
    ledger_database = "skillforge_erasure_ledger"
    env["SKILLFORGE_ERASURE_LEDGER_URL"] = f"postgresql+psycopg://skillforge:{config['POSTGRES_PASSWORD']}@{address}/{ledger_database}"
    import environment

    oidc = environment.identity(state)
    python = ROOT / "apps/api/.venv/bin/python"
    subprocess.run(
        [str(python), "-m", "skillforge.cli", "erasures", "init"],
        cwd=ROOT / "apps/api",
        env=env,
        check=True,
    )
    subprocess.run(
        [str(python), "-m", "alembic", "upgrade", "head"],
        cwd=ROOT / "apps/api",
        env=env,
        check=True,
    )
    subprocess.run(
        [
            str(python),
            "-c",
            "import os; from skillforge.db import set_application_role_password; set_application_role_password(os.environ['SKILLFORGE_APP_DB_PASSWORD'])",
        ],
        cwd=ROOT / "apps/api",
        env=env,
        check=True,
    )
    identities = {email: [oidc["issuer"], subject] for email, subject in oidc["subjects"].items()}
    # The optional per-user administrator from ~/.config/skillforge/dev-accounts.json (issue #259).
    administrator = ["--administrator", f"{oidc['administrator']}={oidc['administrator_name']}"] if oidc.get("administrator") else []
    subprocess.run(
        [str(python), "-m", "skillforge.cli", "seed-demo", *administrator],
        cwd=ROOT / "apps/api",
        env=env,
        input=json.dumps(identities),
        text=True,
        check=True,
    )
    # Keep both bound descriptors open through spawn; there is no allocate/rebind
    # race, and the web origin (the OIDC redirect URI) is known before either starts.
    with socket.socket() as listener, socket.socket() as web_listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        web_listener.bind(("127.0.0.1", 0))
        web_listener.listen()
        api_url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        web_url = f"http://127.0.0.1:{web_listener.getsockname()[1]}"
        env.update(
            SKILLFORGE_API_URL=api_url,
            SKILLFORGE_PUBLIC_APP_URL=web_url,
            SKILLFORGE_CORS_ORIGINS=web_url,
            SKILLFORGE_DEV_LOGIN="false",
            SKILLFORGE_WEB_FD=str(web_listener.fileno()),
            OIDC_ISSUER_URL=oidc["issuer"],
            OIDC_CLIENT_ID=oidc["client_id"],
            OIDC_CLIENT_SECRET=oidc["client_secret"],
            OIDC_REDIRECT_URI=web_url + "/api/v1/auth/callback",
        )
        web_dir = prepare_web_copy(state["project"])
        env["SKILLFORGE_WORKSPACE_ROOT"] = str(web_dir)
        api = subprocess.Popen(
            [
                str(python),
                "-m",
                "uvicorn",
                "skillforge.main:app",
                "--fd",
                str(listener.fileno()),
            ],
            cwd=ROOT / "apps/api",
            env=env,
            pass_fds=(listener.fileno(),),
        )
        web = None
        worker = None
        beat = None
        try:
            web = subprocess.Popen(
                ["node", str(ROOT / "scripts/dev/web-server.cjs")],
                cwd=web_dir,
                env=env,
                pass_fds=(web_listener.fileno(),),
            )
            worker = subprocess.Popen(
                [str(python), "-m", "celery", "-A", "skillforge.worker", "worker", "--loglevel=INFO"],
                cwd=ROOT / "apps/api",
                env=env,
            )
            beat = subprocess.Popen(
                [
                    str(python),
                    "-m",
                    "celery",
                    "-A",
                    "skillforge.worker",
                    "beat",
                    "--loglevel=INFO",
                    "--schedule",
                    str(Path(state["temporary"]) / "celerybeat-schedule"),
                ],
                cwd=ROOT / "apps/api",
                env=env,
            )
            print("API: " + api_url, flush=True)
            print("Sign-in accounts: python3 scripts/dev/environment.py accounts", flush=True)
            while api.poll() is None and web.poll() is None and worker.poll() is None and beat.poll() is None:
                time.sleep(0.5)
            raise RuntimeError("a development server exited")
        except KeyboardInterrupt:
            pass
        finally:
            for process in [web, api, worker, beat]:
                if process is not None and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    import environment

    state = environment.read_state(Path(sys.argv[1]))
    serve(state, environment.endpoints(state))
