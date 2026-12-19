#!/usr/bin/env python3
"""Per-worktree local services. Resources are identified by an unpredictable project id."""

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".local/environment.json"
PORTS = {
    "postgres": [5432],
    "valkey": [6379],
    "minio": [9000, 9001],
    "mailpit": [1025, 8025],
    "keycloak": [8080],
}
KEYCLOAK_IMAGE = "quay.io/keycloak/keycloak:26.8.3"
REALM = "skillforge"
CLIENT_ID = "skillforge-web"
# Demo accounts. Staff emails must match skillforge.services.STAFF_ACCOUNTS; the platform account matches PLATFORM_ACCOUNT.
STAFF = [
    ("admin@acme.test", "Ada", "Admin"),
    ("author@acme.test", "Grace", "Author"),
    ("recruiter@acme.test", "Rick", "Recruiter"),
    ("interviewer@acme.test", "Ivy", "Interviewer"),
    ("auditor@acme.test", "Aud", "Auditor"),
    ("platform@skillforge.test", "Pat", "Platform"),
]


def keycloak_realm(client_secret, password):
    """Local-only realm. Loopback redirect URIs match any port (RFC 8252)."""
    return {
        "realm": REALM,
        "enabled": True,
        "displayName": "SkillForge",
        "sslRequired": "external",
        "registrationAllowed": False,
        "loginWithEmailAllowed": True,
        "duplicateEmailsAllowed": False,
        "resetPasswordAllowed": True,
        "rememberMe": False,
        "bruteForceProtected": True,
        "otpPolicyType": "totp",
        "otpPolicyAlgorithm": "HmacSHA1",
        "otpPolicyDigits": 6,
        "otpPolicyPeriod": 30,
        "smtpServer": {"host": "mailpit", "port": "1025", "from": "no-reply@skillforge.test", "fromDisplayName": "SkillForge"},
        "clients": [
            {
                "clientId": CLIENT_ID,
                "name": "SkillForge",
                "enabled": True,
                "protocol": "openid-connect",
                "publicClient": False,
                "clientAuthenticatorType": "client-secret",
                "secret": client_secret,
                "standardFlowEnabled": True,
                "implicitFlowEnabled": False,
                "directAccessGrantsEnabled": False,
                "serviceAccountsEnabled": False,
                "redirectUris": ["http://127.0.0.1/api/v1/auth/callback"],
                "webOrigins": [],
                "attributes": {"pkce.code.challenge.method": "S256", "post.logout.redirect.uris": "http://127.0.0.1/"},
            }
        ],
        "users": [
            {
                "id": str(uuid.uuid4()),
                "username": email,
                "email": email,
                "emailVerified": True,
                "enabled": True,
                "firstName": first,
                "lastName": last,
                "credentials": [{"type": "password", "value": password, "temporary": False}],
                "requiredActions": ["CONFIGURE_TOTP"] if email == "platform@skillforge.test" else [],
            }
            for email, first, last in STAFF
        ],
    }


def identity(state):
    """Keycloak settings for serve.py, read from the private 0600 Compose file."""
    config = json.loads(Path(state["compose"]).read_text())
    if "keycloak" not in config["services"]:
        raise SystemExit("This environment predates Keycloak. Run `environment.py cleanup`, then `environment.py start`.")
    realm = json.loads(config["configs"]["realm"]["content"])
    return {
        "issuer": "http://" + endpoints(state)["keycloak:8080"] + "/realms/" + REALM,
        "client_id": CLIENT_ID,
        "client_secret": realm["clients"][0]["secret"],
        "subjects": {user["email"]: user["id"] for user in realm["users"]},
        "password": realm["users"][0]["credentials"][0]["value"],
    }


def command(state, *args):
    return subprocess.check_output(
        [
            "docker",
            "compose",
            "--project-name",
            state["project"],
            "--file",
            state["compose"],
            *args,
        ],
        text=True,
    )


def read_state(path=STATE):
    state = json.loads(path.read_text())
    if state["root"] != str(ROOT) or not state["project"].startswith("skillforge-") or Path(state["compose"]).parent != path.parent:
        raise ValueError("environment does not belong to this worktree")
    return state


def start(path=STATE):
    path.parent.mkdir(parents=True, exist_ok=True)
    project = "skillforge-" + uuid.uuid4().hex
    temporary = tempfile.mkdtemp(prefix=project + "-")
    state = dict(
        project=project,
        root=str(ROOT),
        compose=str(path.parent / (project + ".json")),
        temporary=temporary,
    )
    # Exclusive creation prevents concurrent starts from taking over one worktree.
    try:
        with path.open("x") as out:
            json.dump(state, out)
    except BaseException:
        os.rmdir(temporary)
        raise
    password = secrets.token_hex(24)
    services = {
        "postgres": dict(
            image="postgres:17.6",
            environment={
                "POSTGRES_USER": "skillforge",
                "POSTGRES_PASSWORD": password,
                "POSTGRES_DB": project.replace("-", "_"),
            },
            volumes=["pg:/var/lib/postgresql/data"],
            healthcheck=dict(
                test=["CMD-SHELL", "pg_isready -U skillforge"],
                interval="2s",
                timeout="5s",
                retries=30,
            ),
        ),
        "valkey": dict(
            image="valkey/valkey:8.1.4",
            healthcheck=dict(
                test=["CMD", "valkey-cli", "ping"],
                interval="2s",
                timeout="5s",
                retries=30,
            ),
        ),
        "minio": dict(
            image=os.environ.get("SKILLFORGE_DEV_MINIO_IMAGE", "minio/minio:RELEASE.2025-09-07T16-13-09Z"),
            command=["server", "/data", "--console-address", ":9001"],
            environment={
                "MINIO_ROOT_USER": "skillforge",
                "MINIO_ROOT_PASSWORD": password,
            },
            volumes=["objects:/data"],
        ),
        "mailpit": dict(image="axllent/mailpit:v1.27.7"),
        "keycloak": dict(
            image=KEYCLOAK_IMAGE,
            command=["start-dev", "--import-realm", "--health-enabled=true"],
            environment={"KC_BOOTSTRAP_ADMIN_USERNAME": "admin", "KC_BOOTSTRAP_ADMIN_PASSWORD": password},
            configs=[dict(source="realm", target="/opt/keycloak/data/import/skillforge-realm.json", mode=0o444)],
            healthcheck=dict(
                test=[
                    "CMD-SHELL",
                    "exec 3<>/dev/tcp/127.0.0.1/9000 && printf 'GET /health/ready HTTP/1.0\\r\\n\\r\\n' >&3 && grep -q UP <&3",
                ],
                interval="3s",
                timeout="5s",
                retries=60,
                start_period="10s",
            ),
        ),
    }
    for name, service in services.items():
        service["ports"] = [dict(target=port, host_ip="127.0.0.1", published="0", protocol="tcp") for port in PORTS[name]]
        service["labels"] = {"skillforge.environment": project}
    realm = keycloak_realm(secrets.token_urlsafe(32), secrets.token_urlsafe(12))
    config = dict(services=services, volumes={"pg": {}, "objects": {}}, configs={"realm": {"content": json.dumps(realm)}})
    compose = Path(state["compose"])
    compose.write_text(json.dumps(config))
    compose.chmod(0o600)
    try:
        command(state, "up", "--detach", "--wait", "--wait-timeout", "240")
    except BaseException:
        # Ownership is retained for explicit retry/cleanup if Docker is unavailable.
        raise
    return state


def endpoints(state):
    return {f"{name}:{port}": command(state, "port", name, str(port)).strip() for name, ports in PORTS.items() for port in ports}


def remove_temporary(state):
    """Remove only this project's temporary directory. Missing directories are success."""
    project = state["project"]
    if not re.fullmatch(r"skillforge-[0-9a-f]{32}", project):
        raise ValueError("temporary directory does not belong to this environment")
    temporary = Path(state["temporary"])
    if not temporary.exists():
        return
    resolved = temporary.resolve()
    temp_root = Path(tempfile.gettempdir()).resolve()
    if resolved == temp_root or temp_root not in resolved.parents:
        raise ValueError("refusing to remove a path outside this environment's temporary directory")
    if not resolved.name.startswith(project + "-"):
        raise ValueError("temporary directory does not belong to this environment")
    shutil.rmtree(resolved)


def stop(state, cleanup=False):
    # Exact random project plus its generated config: never global prune.
    command(state, "down", *(["--volumes"] if cleanup else []))
    if cleanup and re.fullmatch(r"skillforge-[0-9a-f]{32}", state["project"]):
        # Private web copy made by serve.py for this exact project only.
        shutil.rmtree(ROOT / ".local" / state["project"], ignore_errors=True)


def health(state):
    raw = command(state, "ps", "--format", "json")
    rows = json.loads(raw) if raw.lstrip().startswith("[") else [json.loads(line) for line in raw.splitlines()]
    if len(rows) != len(PORTS) or any(row["State"] != "running" or row.get("Health") not in ("", "healthy", None) for row in rows):
        raise ValueError("environment is not healthy")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "endpoints", "accounts", "health", "stop", "cleanup", "serve"])
    args = parser.parse_args()
    if args.action == "start":
        if STATE.exists():
            state = read_state()
            command(state, "up", "--detach", "--wait", "--wait-timeout", "240")
        else:
            state = start()
    else:
        state = read_state()
    if args.action in ("start", "endpoints"):
        print(json.dumps(endpoints(state), indent=2))
    elif args.action == "accounts":
        details = identity(state)
        print("Sign-in accounts (local only, password shared by all):")
        for email, _, _ in STAFF:
            extra = ""
            if email == "admin@acme.test":
                extra = "  (also in Globex Research: choose an organization after sign-in)"
            elif email == "platform@skillforge.test":
                extra = "  (platform administrator, OTP required at Keycloak)"
            print("  " + email + extra)
        print("Password: " + details["password"])
        print("Keycloak admin console: " + details["issuer"].rsplit("/realms/", 1)[0] + "/admin/ (user admin, password in the Compose file)")
    elif args.action == "health":
        health(state)
        print("services healthy")
    elif args.action in ("stop", "cleanup"):
        stop(state, args.action == "cleanup")
        if args.action == "cleanup":
            remove_temporary(state)
            Path(state["compose"]).unlink()
            STATE.unlink()
    elif args.action == "serve":
        from serve import serve

        serve(state, endpoints(state))


if __name__ == "__main__":
    main()
