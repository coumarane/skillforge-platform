# Deployment strategy

| | |
| --- | --- |
| Status | Phase 0 design. Nothing is deployed. |
| Version | 0.1.0 |
| Date | 2026-12-17 |

SkillForge is self-hosted and cloud-agnostic. Phase 1 delivery is a local Docker Compose stack and CI. Kubernetes and Terraform are the production shape and are not applied in Phase 0 or without an explicit approval to create real infrastructure.

## 1. Environments

| Environment | Purpose | Where it runs | Data |
| --- | --- | --- | --- |
| Local | Developer loop | Docker Compose on a workstation | Synthetic |
| Development | Shared integration | Operator cluster, only after approval | Synthetic |
| Staging | Release candidate | Separate cluster or namespace boundary, separate database | Synthetic or anonymized. No production candidate data. |
| Production | Real assessments | Separate account or cluster | Real data, backups on |

Rules:

- Environments do not share databases, buckets, or OIDC clients.
- Production credentials are not present on developer machines except through a short-lived, audited break-glass path the operator defines.
- `execution_enabled` is false in every environment until the security checklist is signed for that environment. Signing it in development does not flip staging.

## 2. Local Compose

Phase 1 Compose services, all version-pinned, no `latest`:

| Service | Image line | Notes |
| --- | --- | --- |
| `postgres` | `postgres:17` pinned to a minor once chosen | Application database |
| `keycloak-postgres` | same major | Separate database |
| `valkey` | Valkey 8 line, pinned | Broker and rate-limit store |
| `minio` | Current stable MinIO, pinned | Two buckets |
| `keycloak` | `26.8` pinned patch | Realm imported from a committed realm file without secrets |
| `mailpit` | Pinned | Captures invitation mail |
| `api` | Local build | |
| `worker` | Same image | |
| `web` | Local build | |

Compose is not the production deployment. It is the contract for ports and environment variable names, aligned with `.env.example`.

## 3. Production topology

Kubernetes namespace `skillforge` for the control plane:

| Workload | Replicas | Notes |
| --- | --- | --- |
| `web` | 2+ | Next.js |
| `api` | 2+ | No session affinity required |
| `worker` | 2+ | Queue consumers |
| `beat` | 1 | Exactly one |
| `keycloak` | 2+ when HA is required | Operator's identity tier |

Data services may be managed by the operator outside the namespace: PostgreSQL, Valkey-compatible broker, S3-compatible storage. Helm charts for in-cluster data stores are acceptable for a small install and should be labeled as not the high-availability pattern.

The execution plane is a different node pool with taints, a different service account, and network policies that deny routes to the control-plane data stores. It is not created in Phase 1.

Ingress terminates TLS. Internal traffic between web and API should still be authenticated at the session layer so a cluster-internal client is not trusted merely for being inside the namespace.

## 4. Configuration and secrets

- Configuration is environment variables, described by the settings model.
- Secrets mount from the operator's secret store (Kubernetes Secrets sealed or external, cloud secret manager when one is approved).
- The application database role `skillforge_app` is created by migrations without a password. After migrate, the operator sets the password from the secret store and puts it only in `DATABASE_URL`. An existing database that already ran revision `0001` keeps working until that rotation; nothing in a later migration rewrites the password.
- No secret in a ConfigMap, image, or Helm `values.yaml` committed to git.
- `values.yaml` in git contains non-secret defaults. `values-production.yaml` with secrets is not a pattern we use. Production secrets stay outside git.
- Terraform state, when it exists, is remote, encrypted, and access-controlled. Local state files are gitignored.

Workload identity is preferred over static cloud keys when a cloud is approved. Phase 1 has no cloud API calls, so there is nothing to identify.

## 5. Infrastructure as code

```text
infrastructure/
  docker/          # Dockerfiles, when the apps exist
  helm/skillforge/ # Control-plane chart, Phase 1 after Compose works
  terraform/
    modules/       # Network, database, cluster building blocks. No environment inside a module.
    environments/
      dev/
      staging/
      prod/
```

Modules do not contain environment-specific account ids. Environments pass variables. A module that creates paid resources includes a description of the cost driver in its README when that module is written.

Terraform is the language the prompt requires. Terraform's license is BSL, not OSI-approved. OpenTofu accepts the same configuration. **Proposed:** write Terraform-compatible configuration and let the owner choose the CLI before the first real apply. Phase 1 does not need either CLI if Compose and Helm are enough for local and the first cluster experiment. See ADR 0003.

No `terraform apply` is part of Phase 0 or of an agent's default Phase 1 work.

## 6. CI/CD

```mermaid
flowchart LR
  pr[Pull request]
  lint[Lint and typecheck]
  unit[Unit tests]
  integ[Integration tests]
  scan[Dependency secret and SAST scan]
  build[Image build]
  sbom[SBOM and image scan]
  publish[Publish image by digest]
  deploy[Deploy staging]
  pr --> lint
  lint --> unit
  unit --> integ
  pr --> scan
  integ --> build
  scan --> build
  build --> sbom
  sbom --> publish
  publish --> deploy
```

| Workflow | Trigger | Blocks merge |
| --- | --- | --- |
| Web lint, typecheck, Vitest | PR | yes |
| API lint, typecheck, Pytest unit | PR | yes |
| Integration tests with PostgreSQL | PR | yes, once they exist |
| Secret scanning and dependency review | PR | yes |
| SAST | PR | yes for high severity once the tool is chosen |
| Container build, scan, SBOM | Main branch and tags | yes before publish |
| Helm lint and template | PR when the chart exists | yes |
| Terraform fmt and validate | PR when modules exist | yes |
| Deploy | Manual approval on the environment | n/a |

Images are tagged with the git SHA and referred to by digest in Helm values for a release. Tags are not `latest`.

Deployment to staging and production is a manual approval even after CI is green. Production deploy is a human action, not a push to `main`.

The first Phase 1 CI slice is lint and unit tests only. Image publish waits until there is a Dockerfile. Deploy workflows wait until there is an environment the owner has approved.

Actions are pinned by commit SHA when the workflows are written, not by a floating tag.

## 7. Release

- Semantic versioning. Phase 0 is 0.0.1 and is documentation only; it was first recorded as 0.1.0 and renamed on 2026-12-21. Phase 1 is 0.1.0, starting with the release candidate 0.1.0-rc.1.
- The changelog is updated in the same change as a user-visible behavior change.
- Database migrations run as a job before the new API rolls out, using the migration role. The API refuses to start if the schema revision is older than the code requires, and a migration is backward compatible for one release when a rolling deploy requires it (expand, deploy, contract in the next release).

## 8. Go-live gates

Before an environment holds real candidate data:

- TLS on every public name.
- Distinct secrets from other environments.
- Backups enabled and one restore drill recorded.
- `execution_enabled` false, unless the security checklist is signed for that environment.
- Privacy notice URL configured.
- Keycloak registration closed, redirect URIs exact.
- Audit log shipping to the operator's retention target.
- Owner has named who receives security reports.

## 9. What agents and contributors must not do

- Create cloud accounts, clusters, databases, or registries "to try the deploy".
- Put production-like data in local Compose.
- Copy a kubeconfig or a cloud token into the repository or into chat logs.
- Flip execution on as part of a feature branch.
