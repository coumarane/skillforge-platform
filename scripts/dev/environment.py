#!/usr/bin/env python3
"""Per-worktree local services. Resources are identified by an unpredictable project id."""

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import tempfile
import time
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


PLATFORM_EMAIL = "platform@skillforge.test"
# Optional per-user settings for local stacks (issue #259). The file lives outside the repository so a personal
# address or password is never committed. Without it, stacks keep a random password and synthetic accounts only.
# Compose ignores top-level x- keys; this one names the extra local administrator for serve.py and `accounts`.
ADMINISTRATOR_KEY = "x-skillforge-local-administrator"
LOCAL_ACCOUNTS = Path.home() / ".config/skillforge/dev-accounts.json"
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
# Authentication references become the ID token's amr claim. SkillForge grants platform permissions only when amr
# names a second factor (specs/004), so the browser flow tags the password and OTP steps.
REFERENCE_MAX_AGE = "43200"


def totp(secret, at=None):
    """RFC 6238 code for a raw Keycloak OTP secret (local accounts only)."""
    counter = struct.pack(">Q", int(time.time() if at is None else at) // 30)
    digest = hmac.new(secret.encode(), counter, hashlib.sha1).digest()
    offset = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def _browser_flow():
    def step(authenticator, requirement, priority, config=None):
        execution = {"authenticator": authenticator, "requirement": requirement, "priority": priority, "authenticatorFlow": False}
        if config:
            execution["authenticatorConfig"] = config
        return execution

    def subflow(alias, requirement, priority):
        return {"flowAlias": alias, "requirement": requirement, "priority": priority, "authenticatorFlow": True}

    return (
        [
            {
                "alias": "skillforge-browser",
                "providerId": "basic-flow",
                "topLevel": True,
                "builtIn": False,
                "authenticationExecutions": [step("auth-cookie", "ALTERNATIVE", 10), subflow("skillforge-forms", "ALTERNATIVE", 20)],
            },
            {
                "alias": "skillforge-forms",
                "providerId": "basic-flow",
                "topLevel": False,
                "builtIn": False,
                "authenticationExecutions": [
                    step("auth-username-password-form", "REQUIRED", 10, "skillforge-pwd"),
                    subflow("skillforge-otp", "CONDITIONAL", 20),
                ],
            },
            {
                "alias": "skillforge-otp",
                "providerId": "basic-flow",
                "topLevel": False,
                "builtIn": False,
                "authenticationExecutions": [
                    step("conditional-user-configured", "REQUIRED", 10),
                    step("auth-otp-form", "REQUIRED", 20, "skillforge-otp-ref"),
                ],
            },
        ],
        [
            {"alias": "skillforge-pwd", "config": {"default.reference.value": "pwd", "default.reference.maxAge": REFERENCE_MAX_AGE}},
            {"alias": "skillforge-otp-ref", "config": {"default.reference.value": "otp", "default.reference.maxAge": REFERENCE_MAX_AGE}},
        ],
    )


def local_accounts(path=None):
    """Read the optional per-user account file. Returns {} when there is none.

    {"password": "...", "administrator": {"email": "...", "name": "..."}}; both keys are optional.
    """
    path = Path(path or os.environ.get("SKILLFORGE_DEV_ACCOUNTS") or LOCAL_ACCOUNTS).expanduser()
    if not path.exists():
        return {}
    resolved = path.resolve()
    if resolved == ROOT or ROOT in resolved.parents:
        raise SystemExit(f"{path} is inside the repository. Keep local accounts outside it, for example in {LOCAL_ACCOUNTS}.")
    data = json.loads(resolved.read_text())
    if not isinstance(data, dict) or set(data) - {"password", "administrator"}:
        raise SystemExit(f"{path}: expected an object with optional keys password and administrator")
    accounts = {}
    if "password" in data:
        if not isinstance(data["password"], str) or len(data["password"]) < 8:
            raise SystemExit(f"{path}: password must be a string of at least 8 characters")
        accounts["password"] = data["password"]
    if "administrator" in data:
        admin = data["administrator"]
        email = admin.get("email", "") if isinstance(admin, dict) else ""
        if not EMAIL.fullmatch(email) or email.lower() in {e for e, _, _ in STAFF}:
            raise SystemExit(f"{path}: administrator.email must be a new email address")
        name = (admin.get("name") or email.split("@")[0]).strip()
        first, _, last = name.partition(" ")
        accounts["administrator"] = {"email": email.lower(), "name": name, "first": first, "last": last or "Administrator"}
    return accounts


def keycloak_realm(client_secret, password, otp_secret, extra_administrator=None, ids=None):
    """Local-only realm. Loopback redirect URIs match any port (RFC 8252).

    ids maps email to an existing Keycloak user id, so re-applying the realm keeps the subjects the database links to.
    """
    ids = ids or {}
    people = list(STAFF)
    if extra_administrator:
        people.append((extra_administrator["email"], extra_administrator["first"], extra_administrator["last"]))
    flows, authenticator_config = _browser_flow()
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
        "browserFlow": "skillforge-browser",
        "authenticationFlows": flows,
        "authenticatorConfig": authenticator_config,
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
                "protocolMappers": [
                    {
                        "name": "amr",
                        "protocol": "openid-connect",
                        "protocolMapper": "oidc-amr-mapper",
                        "config": {"id.token.claim": "true", "access.token.claim": "false", "introspection.token.claim": "false"},
                    }
                ],
            }
        ],
        "users": [
            {
                "id": ids.get(email) or str(uuid.uuid4()),
                "username": email,
                "email": email,
                "emailVerified": True,
                "enabled": True,
                "firstName": first,
                "lastName": last,
                "credentials": [{"type": "password", "value": password, "temporary": False}]
                + (
                    [
                        {
                            "type": "otp",
                            "userLabel": "local",
                            "secretData": json.dumps({"value": otp_secret}),
                            "credentialData": json.dumps({"subType": "totp", "digits": 6, "counter": 0, "period": 30, "algorithm": "HmacSHA1"}),
                        }
                    ]
                    if email == PLATFORM_EMAIL
                    else []
                ),
            }
            for email, first, last in people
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
        "administrator": config.get(ADMINISTRATOR_KEY),
        "administrator_name": next(
            (f"{user['firstName']} {user['lastName']}".strip() for user in realm["users"] if user["email"] == config.get(ADMINISTRATOR_KEY)),
            None,
        ),
        "otp_secret": next(
            (json.loads(credential["secretData"])["value"] for user in realm["users"] for credential in user["credentials"] if credential["type"] == "otp"),
            None,
        ),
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
            image=os.environ.get(
                "SKILLFORGE_DEV_MINIO_IMAGE",
                "minio/minio@sha256:a1ea29fa28355559ef137d71fc570e508a214ec84ff8083e39bc5428980b015e",
            ),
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
    accounts = local_accounts()
    realm = keycloak_realm(
        secrets.token_urlsafe(32),
        accounts.get("password") or secrets.token_urlsafe(12),
        secrets.token_hex(10),
        accounts.get("administrator"),
    )
    config = dict(services=services, volumes={"pg": {}, "objects": {}}, configs={"realm": {"content": json.dumps(realm)}})
    if accounts.get("administrator"):
        config[ADMINISTRATOR_KEY] = accounts["administrator"]["email"]
    compose = Path(state["compose"])
    compose.write_text(json.dumps(config))
    compose.chmod(0o600)
    try:
        command(state, "up", "--detach", "--wait", "--wait-timeout", "240")
    except BaseException:
        # Ownership is retained for explicit retry/cleanup if Docker is unavailable.
        raise
    return state


def apply_local_accounts(state):
    """Re-apply the per-user account file to an existing stack's realm. Returns True when the realm changed.

    Without a file, the realm is left as it is. Account ids, the client secret and the OTP secret are kept.
    """
    accounts = local_accounts()
    if not accounts:
        return False
    compose = Path(state["compose"])
    config = json.loads(compose.read_text())
    current = json.loads(config["configs"]["realm"]["content"])
    otp = next(
        (json.loads(c["secretData"])["value"] for user in current["users"] for c in user["credentials"] if c["type"] == "otp"),
        secrets.token_hex(10),
    )
    realm = keycloak_realm(
        current["clients"][0]["secret"],
        accounts.get("password") or current["users"][0]["credentials"][0]["value"],
        otp,
        accounts.get("administrator"),
        ids={user["email"]: user["id"] for user in current["users"]},
    )
    admin_email = accounts["administrator"]["email"] if "administrator" in accounts else None
    if realm == current and config.get(ADMINISTRATOR_KEY) == admin_email:
        return False
    config["configs"]["realm"]["content"] = json.dumps(realm)
    config.pop(ADMINISTRATOR_KEY, None)
    if admin_email:
        config[ADMINISTRATOR_KEY] = admin_email
    compose.write_text(json.dumps(config))
    compose.chmod(0o600)
    return True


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
    parser.add_argument("action", choices=["start", "endpoints", "accounts", "otp", "health", "stop", "cleanup", "serve"])
    args = parser.parse_args()
    if args.action == "start":
        if STATE.exists():
            state = read_state()
            changed = apply_local_accounts(state)
            command(state, "up", "--detach", "--wait", "--wait-timeout", "240")
            if changed:
                # Keycloak keeps the realm in the container, so a new realm needs a new container (synthetic data only).
                command(state, "up", "--detach", "--wait", "--wait-timeout", "240", "--force-recreate", "keycloak")
                print("Local accounts applied to Keycloak. Run serve again to link a new administrator.", flush=True)
        else:
            state = start()
    else:
        state = read_state()
    if args.action in ("start", "endpoints"):
        print(json.dumps(endpoints(state), indent=2))
    elif args.action == "accounts":
        details = identity(state)
        print("Sign-in accounts (local only, password shared by all):")
        if details["administrator"]:
            print("  " + details["administrator"] + "  (your local administrator: Organization Administrator in Acme)")
        for email, _, _ in STAFF:
            extra = ""
            if email == "admin@acme.test":
                extra = "  (also in Globex Research: choose an organization after sign-in)"
            elif email == PLATFORM_EMAIL:
                extra = "  (platform administrator: also needs a one-time code, see below)"
            print("  " + email + extra)
        print("Password: " + details["password"])
        if not local_accounts():
            print(f"A new stack gets a new password. To keep one, and to add your own administrator, see {LOCAL_ACCOUNTS}")
            print("(docs/operations/UAT_ACCEPTANCE_CHECKLIST.md, section 1).")
        if details["otp_secret"]:
            secret = base64.b32encode(details["otp_secret"].encode()).decode().rstrip("=")
            print("Platform administrator OTP secret (base32, for an authenticator app): " + secret)
            print("Current one-time code: python3 scripts/dev/environment.py otp")
        print("Keycloak admin console: " + details["issuer"].rsplit("/realms/", 1)[0] + "/admin/ (user admin, password in the Compose file)")
    elif args.action == "otp":
        secret = identity(state)["otp_secret"]
        if not secret:
            raise SystemExit("This environment predates the platform OTP credential. Clean up and start again.")
        print(totp(secret))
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
