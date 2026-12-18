# ADR 0008: Workspace provisioning

- Status: Accepted
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline

## Context

Practical environments differ: a single container, a Kubernetes cluster, a VM, a cloud account, or a product that already provisions developer workspaces. The attempt model should not change when a new environment type is added.

Coder is a credible workspace product. It is also a separate control plane with an AGPL-3.0 core and a commercial enterprise license for production use of its enterprise tree. SkillForge's own license is not chosen yet. Taking an AGPL network dependency, or a paid dependency, needs an owner decision. The first practical challenges (programming and Linux) do not require Coder's product surface.

## Decision

Define one provider interface: `provision`, `start`, `stop`, `get_status`, `execute`, `collect_artifacts`, `destroy`. Operations are asynchronous and idempotent. The workspace state machine in the sandbox design is the only allowed lifecycle.

The first implementation, in Phase 2, is the `container` provider on the isolated execution plane from ADR 0007.

Coder is **not** a dependency in Phases 1–3. A future `coder` provider may wrap Coder's workspace API if the owner accepts the license and the operational cost. Challenge records store a provider key, so that addition does not migrate attempts.

Cloud account providers are out of scope until spend is approved.

## Consequences

- We own provisioning bugs for the container provider.
- We do not inherit Coder's upgrade cycle or AGPL duties in the first practical release.
- The interface must stay small. Provider-specific features do not leak into the attempt aggregate.

## Alternatives considered

- Adopt Coder as the only provisioner. Rejected for now. License, weight, and the fact that exam sandboxes are short-lived and hostile, which is a different profile from a developer workspace.
- Shell scripts per challenge type instead of a provider. Rejected. Cleanup and quotas would be inconsistent, and that is how orphans happen.
