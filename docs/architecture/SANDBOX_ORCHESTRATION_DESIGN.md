# Sandbox orchestration design

| | |
| --- | --- |
| Status | Phase 0 baseline. No provider is implemented. |
| Version | 0.1.0 |
| Date | 2026-12-17 |

Candidate code is untrusted. The sandbox is a separate execution plane with a small provider interface. Phase 1 does not call this interface. Phase 2 implements one provider after the security acceptance checklist is approved.

## 1. Provider interface

```python
class SandboxProvider(Protocol):
    key: str

    async def provision(self, spec: WorkspaceSpec) -> ProviderHandle: ...
    async def start(self, handle: ProviderHandle) -> None: ...
    async def stop(self, handle: ProviderHandle) -> None: ...
    async def get_status(self, handle: ProviderHandle) -> ProviderStatus: ...
    async def execute(self, handle: ProviderHandle, command: Command) -> ExecResult: ...
    async def collect_artifacts(self, handle: ProviderHandle, spec: ArtifactSpec) -> list[Artifact]: ...
    async def destroy(self, handle: ProviderHandle) -> None: ...
```

Every method is safe to call again with the same workspace id.

- `provision` creates resources if they do not exist and returns the existing handle if they do.
- `destroy` succeeds if the resources are already gone.
- `execute` is used by the **trusted** evaluation path and by tightly scoped public-test runs. It is not a general "run this string from the browser" API on the control plane. The terminal uses a dedicated session on the workspace, still authenticated, still non-privileged, and it is not the same channel as hidden tests.
- Providers do not return candidate-controlled objects as official scores.

`WorkspaceSpec` includes organization id, attempt id, image digest or equivalent, resource limits, the public file set, network policy id, and expiry. It does not include database URLs, broker URLs, or object-store credentials for the platform buckets.

## 2. Lifecycle

```mermaid
stateDiagram-v2
  [*] --> requested
  requested --> provisioning: worker claims
  provisioning --> ready: provider provisioned
  provisioning --> failed: error or timeout
  ready --> running: start succeeded
  ready --> failed: start failed
  running --> stopping: submit or stop
  running --> expired: expires_at passed
  running --> failed: health check exhausted
  stopping --> completed: artifacts collected and destroy requested
  expired --> destroying
  failed --> destroying
  completed --> destroying
  destroying --> destroyed: destroy succeeded
  destroying --> failed: destroy keeps failing after retry budget
```

`failed → destroying` is intentional. Failure does not mean "leave the VM running". A destroy that keeps failing stays visible as `failed` with a last error so an operator can reconcile. The reconciler keeps calling `destroy` on a backoff. Orphan cloud resources are a severity-1 operational alert once cloud providers exist.

`destroyed` is terminal.

The state machine lives in one module. Providers do not update arbitrary columns. They return facts. The workspace service applies transitions.

## 3. Orchestration loop

Provisioning is driven by the outbox event `workspace.provision.requested`, written in the same transaction as the workspace row in `requested`.

The worker:

1. Claims the row by transitioning to `provisioning` if the current state is `requested`.
2. Calls `provision` and stores `external_id`.
3. Transitions to `ready`, then `start`, then `running`.
4. On exception, stores the error class and transitions to `failed`, then schedules destroy.

A second worker that picks up the same outbox message sees a non-`requested` state and returns.

Health checks run on an interval while `running`. Three consecutive failures move the workspace to `failed` and then `destroying`.

Expiry is a sweep on `running` and `ready` where `expires_at < now()`. Default lifetime is the attempt deadline plus a grace of 15 minutes so a candidate can submit and the evaluator can collect artifacts. The grace is a proposed default.

## 4. Providers

| Provider key | When | Isolation story | Decision |
| --- | --- | --- | --- |
| `container` | Phase 2, first | Dedicated nodes, gVisor or Kata, non-root, seccomp, default-deny network | **Selected for the first practical release**, subject to the security gate |
| `kubernetes` | Phase 3 | Dedicated namespace per attempt is **not** enough. The provider must add a runtime class and network policy equivalent to the container provider, or use a nested cluster per attempt | Later |
| `vm` | Phase 3 or 4 | Disposable VM is the strongest common option and the slowest | Later, if container isolation is insufficient for a challenge class |
| `coder` | Evaluated, not scheduled | See section 6 | Not selected |
| `aws`, `azure` | Phase 4 only with spend approval | Account or subscription per attempt, SCP or Azure Policy deny list, no metadata credentials for the platform account | Not designed in detail until approved |

The container provider's minimum controls are restated in ADR 0007 and the threat model. This document does not weaken them.

Images for candidate workloads are pinned by digest. The image build is ours or the challenge author's, scanned before it can be referenced. A challenge cannot point at an arbitrary registry tag.

## 5. Network, credentials, and quotas

Default network policy: deny all ingress except the terminal gateway, deny all egress. A challenge may add explicit egress hosts. Those hosts are part of the published challenge and are reviewed with it. Egress to `169.254.169.254`, link-local ranges, and the platform's private subnets is denied even if a challenge asks for them. The provider rejects such a spec.

The terminal gateway is the only public entry to the workspace network. It authenticates the realtime ticket, then proxies bytes. It does not parse shell commands.

Quotas on the organization: `concurrent_workspaces`, `cpu_millis`, `memory_mb`, `disk_mb`. Phase 1 stores the JSON. Phase 2 enforces `concurrent_workspaces` before `provision`. CPU and memory are enforced by the runtime and checked against the quota so one organization cannot request a larger pod than its quota allows.

Usage is recorded on the workspace row: started at, stopped at, cpu and memory limits requested. That is cost attribution's raw material. It is not a bill.

## 6. Coder evaluation

Coder was evaluated as a possible workspace provider. Findings as of 2026-12-17:

| Topic | Finding |
| --- | --- |
| What it is | Self-hosted platform that provisions workspaces from Terraform templates and connects through its own agent |
| API | REST API under `/api/v2` for workspaces, templates, and lifecycle. A provider could call create, start, stop, and delete |
| License | The core project is AGPL-3.0. The `enterprise/` tree is under a separate license that requires a commercial agreement for production use |
| Operational cost | Another control plane to run, upgrade, and secure, with its own database and Terraform execution |
| Fit | Strong for long-lived developer workspaces. Heavier than SkillForge needs for a short-lived exam sandbox |
| Constraint | AGPL obligations apply to network use of modified server code. Enterprise features needed for a commercial hosted offering may require a paid license |

**Decision:** do not take a Coder dependency in Phases 1–3. The provider interface leaves room for a `coder` provider if the owner later accepts the license and the operational cost. Challenge definitions name a provider key, so adding Coder later does not change the attempt model. See ADR 0008.

## 7. Reconciliation and orphans

Every five minutes the reconciler:

- Lists provider resources tagged `skillforge-workspace-id` and `skillforge-organization-id`.
- Compares them to workspace rows.
- Destroys provider resources whose row is `destroyed` or missing.
- Marks rows stuck in `provisioning` past the provision timeout as `failed`.

Tags are mandatory on every resource the provider creates. A resource without the tags is outside this loop and should not be created by our code.

The reconciler identity can destroy execution-plane resources. It cannot read the application database's confidential columns beyond workspace ids, and it cannot read candidate submissions. Use a narrow query or a view.

## 8. What the candidate can do

| Action | Path |
| --- | --- |
| Open terminal | Realtime ticket bound to workspace id and user id, 60-second expiry, single use for the upgrade |
| Write files | Workspace API that streams into the workspace volume, size-limited |
| Run public tests | `execute` with a command fixed by the challenge, not a command typed by the candidate |
| Submit | Control-plane submit. The worker then `collect_artifacts` using the challenge allowlist and runs trusted evaluation |

A candidate-typed command runs only inside the terminal session of their workspace. It is not retrieved later and executed on the worker host.

## 9. Observability

Metrics: `workspace_state` gauge by provider and organization, `provision_duration_seconds`, `destroy_failures_total`, `active_workspaces`. Logs include workspace id and organization id. Logs omit command contents by default. A debug flag for a single workspace may log commands for an operator investigation and must itself be audited. That flag is off in the Phase 2 default.

## 10. Acceptance before enablement

`execution_enabled` stays false until the numbered checklist in `docs/security/SECURITY_ARCHITECTURE.md` passes against the real provider, not against a mock. The threat model maps those checks to threat IDs. The API rejects publish and provision of workspace-backed challenges while the flag is false.
