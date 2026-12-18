# ADR 0007: Sandbox isolation

- Status: Accepted
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline

## Context

Practical challenges run candidate-supplied commands. A container on the API cluster with a mounted Docker socket, a privileged flag, or a node IAM role is a path to the database and the confidential tests. Threats T-01, T-02, and T-34 are critical.

The product prompt requires gVisor, Kata, or disposable VMs, non-root execution, dropped capabilities, seccomp, default-deny networking, and no platform credentials in the candidate environment. A namespace is explicitly not a sufficient boundary.

## Decision

Untrusted workloads run only on an execution plane that:

- Uses gVisor, Kata Containers, or a disposable VM.
- Runs as non-root with privilege escalation disabled and capabilities dropped.
- Does not mount the host Docker socket and is never privileged.
- Applies a default-deny network policy, including an explicit deny for link-local and cloud metadata addresses.
- Has no cloud identity and no injected platform secret.
- Enforces CPU, memory, PID, disk, and wall-clock limits.

Hidden tests and official scoring run in a trusted worker, not in the candidate workspace.

`execution_enabled` defaults to false. It stays false until the acceptance checklist in `docs/security/SECURITY_ARCHITECTURE.md` passes against the real provider in that environment.

Phase 1 ships no execution API.

## Consequences

- The first practical milestone is slower than "just start a pod". That delay is the decision.
- Cluster policy and runtime class are part of the product, not an install footnote.
- Some convenient debugging shortcuts are forbidden. There is no break-glass privileged workspace for candidates.

## Alternatives considered

- Rootless Docker on the API host. Rejected as the candidate boundary. It is not the isolation level this product promises.
- Kubernetes namespace per candidate and nothing else. Rejected. Recorded as T-34 so it is not reintroduced as a provider.
- Enabling a "dev-only privileged mode" in shared environments. Rejected. The flag would leak into a demo that uses real challenge content.
