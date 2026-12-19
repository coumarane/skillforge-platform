# Overnight Cursor execution report — 2026-12-19

This is an execution snapshot. GitHub Issues remain authoritative for status.

| | |
| --- | --- |
| Agent | cursor |
| Operator | coumarane |
| Starting `main` | `e80340cd0a27976db06a2a8aef215bdfd8175590` |
| `main` at continuation | `82ab39d5f52bff4fe6759340909ff2df924fdfce` |
| `main` at autonomous-mode start | `935f56b7a65be45c7e2694befd6c400de5996694` |
| `main` at this snapshot | `70e66df328ddfabc1b4e80bebb88508545c4cc93` |
| Open issues at start | 59 |
| Open issues at continuation | 51, plus this documentation issue |
| Open product issues at this snapshot | 24, including unmerged #12 |
| Independent review | Not done. Every overnight and autonomous-mode merge needs retrospective Claude Code review. Cursor self-review is not independent review. |
| Operating mode | Temporary autonomous Cursor mode, `docs/agents/AUTONOMOUS_MODE_2026-12-19.md`. |

## Completed issues

| Issue | Result | Pull request | Squash commit | Session |
| --- | --- | --- | --- | --- |
| #65 | Merged | https://github.com/coumarane/skillforge-platform/pull/78 | `0b099f0e72305bb817ef8cff0e2b3182f62973c7` | `a170d136-3c71-4602-8929-e7e50b92063f` |
| #63 | Merged | https://github.com/coumarane/skillforge-platform/pull/79 | `6c5baa6eba76891864dd02b637f065e85219f043` | `feeb1bd2-0cab-42e0-86f2-8e0582b32195` |
| #64 | Merged | https://github.com/coumarane/skillforge-platform/pull/80 | `bc8d357e0b460c7151de2404bf934faac8c48ec5` | `191281df-7fc4-4b6f-b9df-c683352a280f` |
| #69 | Merged | https://github.com/coumarane/skillforge-platform/pull/81 | `ef96d59fb8b8afddfd58a7d84b89d7b41a4b4a35` | `fe6257de-8579-438c-b7ba-e1306d31e489` |
| #70 | Merged | https://github.com/coumarane/skillforge-platform/pull/82 | `a1262c7b2a1c269a1b99dd78d3a34fd19d9ca67b` | `399e3c9a-3b1c-4838-9b9e-4d1de3b77aeb` |
| #75 | Closed with evidence; no code change | none | none | `71fdccff-ce99-42d2-90a2-80efb7014b76` |
| #68 | Merged | https://github.com/coumarane/skillforge-platform/pull/83 | `faa14d5dd8cca9bf4d44e7bf60b000fb4ec5952f` | `27e1a926-960f-4f16-bed8-cd2c8c1b374f` |
| #67 | Merged | https://github.com/coumarane/skillforge-platform/pull/84 | `b0cc8feef9e5d9c1984cb5a1d750ac1b2ecb741d` | `885c404d-504e-4ac3-90a1-3146ef732589` |
| #85 | Merged | https://github.com/coumarane/skillforge-platform/pull/86 | `82ab39d5f52bff4fe6759340909ff2df924fdfce` | `4877c236-8a8c-4f4e-a498-cf1d4c065e01` |
| #87 | Merged | https://github.com/coumarane/skillforge-platform/pull/88 | `935f56b7a65be45c7e2694befd6c400de5996694` | `da677891-9b34-4543-8014-5d181381c080` |
| #89 | Merged | https://github.com/coumarane/skillforge-platform/pull/91 | `77b41ce6c2549185f0869f68e0b2703b8b6da605` | `6b30a63a-b1c6-4f7f-8399-2e80f9336b95` |
| #90 | Merged | https://github.com/coumarane/skillforge-platform/pull/92 | `f81f105f11e3fa075eb97ee3e0f68125f49b8ce7` | `a82f676c-b38f-40e2-a612-32c7b0baefd5` |
| #13 | Merged | https://github.com/coumarane/skillforge-platform/pull/93 | `77a1b22d2efa03277720af7a77f2bd1748203afc` | `6ed97703-954a-426d-9722-f9a03e4da2d5` |
| #16 | Merged | https://github.com/coumarane/skillforge-platform/pull/94 | `f6b128bc03b4cc44056a4640d1f3484f8f3aeb1a` | `bdc3b2a3-8593-4826-94c1-a98afa30d55a` |
| #14 | Merged | https://github.com/coumarane/skillforge-platform/pull/95 | `14c002ece48ef0a2ed3b5a4a16c6a95e6e0dc596` | `1ad6b8c1-0da1-4796-adb9-f727a0b3cb0d` |
| #19 | Merged | https://github.com/coumarane/skillforge-platform/pull/96 | `a27426157f3da0b466f796873564c39c9d1a007d` | `7d1a74df-4074-4d5d-84fa-3a2e5762ce60` |
| #28 | Merged | https://github.com/coumarane/skillforge-platform/pull/97 | `81e2c14fab435d072a5dad01e98c81063bd02105` | `a0748dac-1d8e-4c7e-a251-d07d2cb6d1b1` |
| #51 | Merged | https://github.com/coumarane/skillforge-platform/pull/98 | `2da2c266ed62bee795cb4e8dcc1ac0a2e73ef66a` | `44a1a360-55ab-4fa5-90ed-9bcd84da1289` |
| #12 | Implemented; left unmerged pending independent review | https://github.com/coumarane/skillforge-platform/pull/99 | none | `789a17fd-20d2-4127-a568-9e14427c2174` |
| #15 | Merged | https://github.com/coumarane/skillforge-platform/pull/100 | `2508ba16aa76ce09a9369a94244d260c6fd45969` | `52a6c813-390d-4980-95ff-d04e4dcee90c` |
| #18 | Closed as already met by #16 | none | none | none |
| #20 | Merged | https://github.com/coumarane/skillforge-platform/pull/101 | `78a428ed569b5264258b86ddac80d6013fbdaa47` | `9cf19ad9-d5ac-47fd-8fcb-4f6cab73bb4f` |
| #21 | Merged | https://github.com/coumarane/skillforge-platform/pull/102 | `da82e4a0c15a133f51b05363a8419bbeae687f7e` | `06e3edda-f990-4b40-b1bf-4cc73bd03b20` |
| #42 | Merged | https://github.com/coumarane/skillforge-platform/pull/103 | `b5eadb3e26d47e9b284c6a8effbc741d4aeca75c` | `81bbb48d-2c05-41ef-a750-36575264dc9a` |
| #31 | Merged | https://github.com/coumarane/skillforge-platform/pull/104 | `ab438315b295aa3bd937ab554c7ddd853720d417` | `56572b55-ce25-4622-873b-b2192f3c304f` |
| #22 | Merged | https://github.com/coumarane/skillforge-platform/pull/105 | `b4e144f4982326a84b000e309f0f8ef46e63ec6a` | `1fa8282e-e1b3-4ec1-b707-b3c67ddaa04d` |
| #23 | Merged | https://github.com/coumarane/skillforge-platform/pull/106 | `3d27c1f4c9d5684a8442405cb494ee8802e57fda` | `5d591657-378f-42ab-ae68-c749c0ece8ff` |
| #24 | Merged | https://github.com/coumarane/skillforge-platform/pull/107 | `a5e7af16b8c63e180f0839b87fd04733eb22ccf4` | `81098c0a-fe1b-4bc1-9621-7d99ff4b314c` |
| #29 | Merged | https://github.com/coumarane/skillforge-platform/pull/108 | `e26f21af7d8fe1a5efa08c88bfa5c4204cb6042e` | `806ea2ce-bb38-4bb9-8f54-ada64a351995` |
| #17 | Merged | https://github.com/coumarane/skillforge-platform/pull/109 | `f0e20c51ff8da20357eaba60b59b7a1932ce73c6` | `69126c7e-6e8d-48e2-9ca1-4fb5214068b0` |
| #32 | Merged | https://github.com/coumarane/skillforge-platform/pull/110 | `9e5ce85ab199e9e4b694256fc30edba2ce872d59` | `61d9f7fc-ea30-4a06-b82d-9b2ce30b63d2` |
| #33 | Merged | https://github.com/coumarane/skillforge-platform/pull/111 | `fd40f1d93e1dff8e813ae5b3187cddd9cfb29480` | `ca868ca3-de1e-4ab8-98dd-1e4f4e7de9ac` |
| #34 | Merged | https://github.com/coumarane/skillforge-platform/pull/112 | `53db0f324690cbbc92f2f3fdcf6ffd9bfa75ec85` | `abb06486-0a44-4ede-b53c-b04c2af2d853` |
| #35 | Merged | https://github.com/coumarane/skillforge-platform/pull/113 | `2856978986377a8168a5958533cb165c3087d920` | `ae17a508-df09-46e8-abd4-8a05638e4f49` |
| #114 | Merged | https://github.com/coumarane/skillforge-platform/pull/115 | `51bfea736b1d0f86fb6b59be63e54335629b518b` | `2c924bb9-cbdc-4c11-a1f6-d34c073a4908` |
| #36 | Merged | https://github.com/coumarane/skillforge-platform/pull/116 | `af18a78d46bd4e2268d69361a3a2ad41144c3d34` | `14cc87f9-3f3d-443f-a1a7-fcaf7441cbd0` |
| #37 | Merged | https://github.com/coumarane/skillforge-platform/pull/117 | `87c6d333590fc6465cf4308e535f50457504d63c` | `e64f4da0-7733-4242-8f09-e2c046e89707` |
| #40 | Merged | https://github.com/coumarane/skillforge-platform/pull/118 | `1af01656abd328ba1e6490cfa248b989a9e4b1d3` | `e14374ef-d957-4e99-9c49-2050e1fc841e` |
| #38 | Merged | https://github.com/coumarane/skillforge-platform/pull/119 | `75f995a50e350028d64543b733654bc3e849acab` | `7584eaa9-7963-40c0-ba23-9be1829aee27` |
| #41 | Merged | https://github.com/coumarane/skillforge-platform/pull/120 | `34241bbd428bcaa1c8757ed3c761f946b7b3698c` | `661c56dc-d27b-4c96-8bb9-57159a0ee95c` |
| #39 | Merged | https://github.com/coumarane/skillforge-platform/pull/121 | `70e66df328ddfabc1b4e80bebb88508545c4cc93` | `d25577cb-ee5a-4175-9a4e-0b9f1836b711` |

Required checks `api`, `web` and `quality` passed on each merged pull request listed above and on `main` after each of those merges. One earlier `quality` run failed because `scripts/ci/install-tools.py` timed out downloading a GitHub release; a rerun passed. Checks were not weakened. PR #99 for #12 is open and unmerged.

## Continuation pass

The owner asked Cursor to continue the remaining 51 open issues after #64. That continuation first stopped because specification and reservation work belonged to Claude Code. The owner then authorized temporary autonomous mode. Cursor released the stale Claude Code reservations, wrote and approved S2–S15 against existing ADRs, and implemented eligible issues in dependency order.

## Validation highlights

- #65: cleanup removes only the current project's temporary directory, including residual Node files.
- #63: Gitleaks, pip-audit and npm audit already ran on pull requests. Documentation now records the exception expiry.
- #64: local drill restored attempt `30de8951-8395-4610-9d8b-330a1627a58c`. No production RPO is claimed.
- #69: `skillforge_app` is created without a password; the password is set after migrate.
- #70: CORS methods and headers are restricted; `/docs`, `/redoc` and `/openapi.json` are local-only.
- #68: local unit 57, integration 53, foundation 44. Replay, reuse 422, missing key, expiry, candidate start, submit, report publish and concurrent invite passed.
- #67: local unit 60, integration 55, foundation 44. Malformed bodies on every body-taking route return 422 without echoing input values.
- #13: login, callback and invitation redemption are rate-limited.
- #16: organization settings, retention, quotas and branding persist. Legal hold blocks deletion.
- #14: staff invitations, role changes, suspend and session revoke.
- #19: unknown challenge types return 422. Public projections are allowlists.
- #28: candidate profiles and positions stay organization-scoped.
- #51: audit hash chain and auditor verification.
- #15: teams accept only active members of the same organization.
- #20 and #21: choice and rubric drafts keep answer keys and author notes off candidate views.
- #42: strategy registry, timeout as `timed_out`, evidence rows.
- #31: illegal candidate status changes return 409. Withdrawn candidates cannot start.
- #22: categories and draft metadata.
- #23: review, publish, archive, new draft version, published freeze.
- #24: public and confidential assets in separate buckets. Candidate confidential reads return 404.
- #29: invitation mail through the outbox. Tokens stay hashed.
- #17: organization suspend revokes sessions and keeps platform audit readable.
- #32: local unit 80, integration 105, foundation 44. Only published versions attach. Weights must be greater than 0.
- #33: local unit 80, integration 108, foundation 44. Start outside the window returns 409. Live mode does not enable observation.
- #34: local unit 80, integration 109, foundation 44. A candidate cannot open another assignment id.
- #35: local unit 80, integration 110, foundation 44. Reload returns the last draft. A stale `draftVersion` returns 409.
- #36: local unit 80, integration 113, foundation 44. Browser remaining time followed the server deadline, then the 900 second accommodation.
- #37: local unit 80, integration 114, foundation 44. Late submit persists `expired`. A replayed submit returns the first result.
- #40: local unit 80, integration 115, foundation 44. Browser exam page showed the frozen tools and documentation policy and the Phase 1 note.
- #38: local unit 80, integration 117, foundation 44. A due attempt expired once. A second sweep was a no-op. A submitted attempt stayed readable.
- #41: local unit 80, integration 119, foundation 44. Randomized attempts could differ. Reload kept the stored order.
- #39: local unit 80, integration 123, foundation 44. Cancel kept submitted attempts. In-progress cancel required confirmation. Reschedule updated the window.

## Architectural decisions

No accepted ADR was overridden.

- #68 follows the issue criterion: a reused key with a different request returns 422 `urn:skillforge:problem:idempotency-key-reuse`. `BACKEND_ARCHITECTURE.md` previously said 409 and was updated in the same change.
- #67 implements S1 request models and the 422 problem body. Response models stay with later route rebuilds so current response shapes remain unchanged.
- S3 keeps dedicated platform administration, MFA, least privilege, audited emergency access, and separation from tenant administration.
- S15 keeps asynchronous idempotent deletion, existing retention defaults, and audit without extra personal data. No legal retention period was invented.
- #35 changes a stale draft write from 412 to 409 to match the issue and S10. Organization `version` conflicts already used 409.
- #19's squash commit on `main` lacks Agent/Issue/Session trailers. Later merges include them.
- #38 adds `skillforge_due_attempts()`, a `SECURITY DEFINER` lookup that returns due attempt ids to the worker. The worker then writes under the organization GUC.

## Security findings

- Candidate code execution stayed disabled. No paid cloud resources were provisioned. Repository visibility, rulesets and scanning stayed unchanged.
- Invitation create responses, including the one-time token, are stored in `idempotency_keys` for 24 hours so a retry can replay the first body. Rows are limited by RLS to the creating principal.
- Validation errors name the field and do not echo tokens or drafts.
- CI still shows a Node.js 20 deprecation annotation on pinned Actions.
- #12 introduces platform administration and break-glass. It stays unmerged until independent review. Its migration `0008_break_glass` collides with later heads and must be rebased before any future merge.
- #53 deletion stays unimplemented and unmerged until independent review.
- Official `minio/minio` images are no longer anonymously pullable. Integration tests use a Chainguard MinIO digest. Local compose still defaults to the official tag.

## Specifications

S1 remains approved in `docs/api/API_DESIGN.md`. S2, S7 and S9 were finalized against owner decisions already recorded. S3–S6, S8 and S10–S15 were written and approved in autonomous mode under `specs/004` through `specs/014`.

## Remaining blockers

| Issue | Status |
| --- | --- |
| #12 | Implemented on PR #99. Unmerged until independent review. |
| #25 | Eligible. Depends on merged #23. |
| #26 | Eligible. Depends on merged #23. |
| #27 | Eligible. Depends on merged #23. |
| #30 | Eligible. Depends on merged #29. |
| #43 | Eligible. Depends on merged #42 and #37. |
| #44 | Eligible. Depends on merged #42 and #37. |
| #55 | Eligible. Depends on merged #14. |
| #56 | Eligible. Depends on merged #21. |
| #57 | Eligible. Depends on merged #33. |
| #58 | Eligible. Depends on merged #37. |
| #45 | Depends on open #43. |
| #46 | Depends on open #43 and #44. |
| #47 | Depends on open #46. |
| #48 | Depends on open #47. |
| #49 | Depends on open #47. |
| #50 | Depends on open #47. |
| #52 | Depends on merged #37 and open #47. |
| #53 | Depends on merged #16 and open #52. Deletion stays unmerged until independent review. |
| #54 | Depends on merged #29 and open #47. |
| #59 | Depends on open #44 and #47. |
| #60 | Depends on open #52. |
| #61 | Depends on open #58. |
| #62 | Depends on open #58 and #59. |

The next eligible product work is #43, then the other eligible issues above. #12 remains the security-sensitive unmerged change.

## Remaining technical debt

- `install-tools.py` can fail CI when a GitHub release download times out.
- The web client still generates a new `Idempotency-Key` on every request unless a caller reuses one.
- `POST /invitations:batch` is documented and not implemented.
- Response models from S1 are not yet declared on existing routes.
- Domain logic still lives largely in `services.py`.
- Practical execution remains off until the security checklist passes.
- The license is unset.
- Local compose still defaults to an unpullable official MinIO tag.
- The prototype exam page does not yet explain a 409 draft conflict.

## Retrospective review priorities

1. #12 / PR #99, because it adds platform administration and break-glass.
2. #17, because it suspends an organization and changes session and audit access.
3. #69 and #70, because they change authentication material and the public HTTP surface.
4. #68 and #29, because they store invitation material under RLS or encrypted outbox payloads.
5. #35, because it changes the draft conflict status from 412 to 409.
6. #38, because the worker lists due attempts through a `SECURITY DEFINER` function.
7. #39, because cancel can mark in-progress attempts cancelled after confirmation.
8. Remaining autonomous-mode merges, all pending independent Claude Code review.
