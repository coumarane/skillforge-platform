---
name: kubernetes-review
description: Review Kubernetes manifests without treating a namespace as isolation. Use when manifests or Helm charts change.
---

# Review Kubernetes manifests without treating a namespace as isolation.

## Purpose

Review Kubernetes manifests without treating a namespace as isolation.

## Preconditions

- The change is configuration, not a deploy to a cluster.
- Execution remains off unless the security checklist has passed.

## Required context

`docs/architecture/SANDBOX_ORCHESTRATION_DESIGN.md` and `docs/security/SECURITY_ARCHITECTURE.md`.

## Execution procedure

1. Confirm the manifest does not mount the host Docker socket or run privileged containers for candidate work.
2. Confirm a namespace is not described as a sufficient boundary.
3. Run `helm lint` when a chart exists and Helm is installed.
4. Reject production credentials in values files.
5. Comment on the pull request.

## Validation requirements

Static review plus helm lint when a chart is present.

## Security constraints

Do not deploy. Do not point kubeconfig at a production cluster. Candidate workloads stay out of the control-plane privilege domain.

## Expected output

A review comment.

## Completion criteria

Isolation claims match the security architecture.
