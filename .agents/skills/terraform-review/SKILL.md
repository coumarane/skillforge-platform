---
name: terraform-review
description: Review Terraform before it is applied. Use when a pull request adds or changes Terraform.
---

# Review Terraform before it is applied.

## Purpose

Review Terraform before it is applied.

## Preconditions

- The change is infrastructure as code, not a cloud apply.
- No paid resources are being provisioned.

## Required context

`docs/operations/DEPLOYMENT_STRATEGY.md` and `.cursor/rules/terraform.mdc`.

## Execution procedure

1. Confirm the change does not apply or provision resources.
2. Check remote state is not committed and variables do not contain secrets.
3. Run `terraform fmt -check` and `terraform validate` in the changed root when the toolchain is available.
4. Reject privileged changes that weaken tenant or execution isolation.
5. Record findings on the pull request.

## Validation requirements

A validate pass, or an explicit statement that the toolchain was unavailable and the review was static only.

## Security constraints

Do not run `terraform apply`. Do not use credentials for a real account. Do not commit `*.tfvars` with secrets.

## Expected output

A review that approves or blocks the plan.

## Completion criteria

No apply was performed, and blocking findings are filed.
