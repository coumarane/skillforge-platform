# Challenge engine design

| | |
| --- | --- |
| Status | Phase 0 baseline |
| Version | 0.1.0 |
| Date | 2026-12-17 |

The challenge engine is the registry and lifecycle around challenge versions. It is not the attempt runner and it is not the scorer. Assessments select published versions. Attempts snapshot them. Evaluation strategies score criteria. Mixing those three produces the conditional maze this design exists to avoid.

## 1. Responsibilities

| Component | Owns | Does not own |
| --- | --- | --- |
| Challenge type | Config schema, submission schema, whether a workspace is required, which strategy keys are legal | HTTP, SQL, scoring math |
| Challenge service | Draft, review, publish, archive, duplicate, preview authorization | Attempt timing |
| Asset store | Public versus confidential bytes and digests | Rendering Markdown |
| Package mapper | Phase 3 YAML ↔ the same domain model | A second store of record |

The database remains the store of record. A Git package is an import and export format.

## 2. Type registry

```python
class ChallengeType(Protocol):
    key: str

    def config_model(self) -> type[BaseModel]: ...
    def submission_model(self) -> type[BaseModel]: ...
    def allowed_strategies(self) -> frozenset[str]: ...
    def requires_workspace(self) -> bool: ...
    def public_projection(self, config: BaseModel) -> BaseModel: ...
```

`public_projection` is an allowlist built field by field from the type's public model. Candidate APIs and attempt snapshots that the browser can read use only that projection. The confidential configuration stays in `evaluation_criteria.configuration` and confidential assets.

Registration is a dict populated at startup from an explicit list in `skillforge.challenges.types`. There is no plugin discovery from a candidate-writable directory. New types are code changes with tests. An unknown key is 422. Phase 1 registers `single_choice`, `multiple_choice`, `true_false`, `free_text` and `scenario`. Workspace types stay unregistered while `execution_enabled` is false.

Phase 1 registrations:

| Key | Workspace | Strategies | Submission |
| --- | --- | --- | --- |
| `single_choice` | no | `exact_match` | `{ "optionId": "..." }` |
| `multiple_choice` | no | `multi_match` | `{ "optionIds": ["..."] }` |
| `true_false` | no | `exact_match` | `{ "value": true }` |
| `free_text` | no | `manual_rubric` | `{ "text": "..." }` |
| `scenario` | no | `manual_rubric` | `{ "text": "..." }` |

A type that `requires_workspace` cannot be published in Phase 1. The publish service asks the registry and rejects those keys until Phase 2 flips the installation flag `execution_enabled`. The flag defaults to false.

## 3. Lifecycle

```mermaid
stateDiagram-v2
  [*] --> draft
  draft --> in_review: author submits
  in_review --> draft: reviewer returns
  in_review --> published: publisher releases
  published --> archived: author archives
  draft --> archived: author discards
```

Publish checks:

- Config validates against the type model.
- At least one criterion exists.
- Every criterion strategy is in `allowed_strategies`.
- Weights are positive and the weighted maximum matches the version `max_score` within a documented tolerance of zero. Proposed rule: `max_score` is the sum of criterion maximums, computed and stored, not typed independently.
- Public assets have digests. Confidential assets are not flagged public.
- `requires_workspace` is false or `execution_enabled` is true.
- The actor has `challenges.publish`.

The publish transaction sets `state = published`, `published_at`, and `content_digest`, then the immutability trigger protects the row.

Duplicate copies the version into a new challenge or a new version number in `draft`, including confidential assets, and clears `published_at`.

Preview builds the public projection and renders sanitized Markdown with `react-markdown` and `rehype-sanitize`. It does not insert an attempt.

Authors record prerequisites between published versions. Template assembly warns when a selected version's prerequisite is missing. Phase 1 does not block the item.

## 4. Content model for objective items

Proposed configuration stored as confidential criterion config, not in the public version body:

```json
{
  "options": [
    { "id": "a", "markdown": "A primary key uniquely identifies a row." },
    { "id": "b", "markdown": "A primary key may be null." }
  ],
  "correctOptionIds": ["a"],
  "scoring": "all_or_nothing"
}
```

The public projection returns options with ids and markdown, never `correctOptionIds`. Option ids are stable for the version so an attempt draft survives an editor reload. They are not reused across versions.

`multiple_choice.scoring` is `all_or_nothing` or `proportional`. Proportional credit is `correctSelected / correctTotal` minus a penalty only if the author sets `penalizeExtra: true`. The default is no negative totals: the criterion score is clamped at 0.

`true_false` is a `single_choice` with two generated options at publish time, so the evaluator stays on `exact_match`. The authoring UI can still show a boolean toggle.

## 5. Markdown and files

Instructions are Markdown. The server stores the source and rejects raw HTML and null bytes on write. Instructions are capped at 20,000 characters. The examination shell and the author preview render that source on the client with `react-markdown`, `skipHtml`, and `rehype-sanitize`. Links keep only `http`, `https`, `mailto` and relative paths. The candidate never receives unsanitized HTML.

Uploads:

- Maximum size 20 MiB in Phase 1, configurable.
- Allowlist of media types for public resources: `text/plain`, `text/markdown`, `application/json`, `application/pdf`, `application/zip`, images `image/png` and `image/jpeg`.
- Zip files are stored as blobs. They are not extracted on the API host in Phase 1.
- Checksum is computed by the API while streaming to object storage. The client-supplied checksum is not trusted.

Object keys:

```text
org/{organization_id}/challenges/{version_id}/public/{asset_id}
org/{organization_id}/challenges/{version_id}/confidential/{asset_id}
```

Two buckets are preferred over one bucket with prefixes: `skillforge-assets` and `skillforge-confidential`. Prefixes inside one bucket are the local-compose fallback if operating two buckets is awkward, and the confidential prefix is still a separate IAM statement before any candidate-facing credential exists. Phase 1 has no candidate-facing storage credential at all. Downloads of public assets go through the API after authorization, which avoids handing out long-lived presigned URLs in the first release. Presigned URLs can be introduced later with a lifetime under five minutes and a specific object key.

## 6. Challenge as Code

Target API version: `skillforge.io/v1`. Phase 3 freezes the schema. Phase 1's Pydantic models are the draft of the same fields so the YAML mapper is not a translation between unrelated concepts.

```yaml
apiVersion: skillforge.io/v1
kind: Challenge
metadata:
  id: 018f5c2a-7b3e-7c11-8a01-223344556677
  name: sql-null-handling
  version: 1.0.0
spec:
  type: single_choice
  title: NULL in a primary key
  difficulty: beginner
  duration: 5m
  skills:
    - key: sql
      name: SQL
  tags: [databases]
  instructions: |
    Choose the correct statement.
  environment:
    provider: none
  evaluation:
    criteria:
      - key: correctness
        weight: 1
        maxScore: 1
        strategy: exact_match
        required: true
  security:
    network: deny
```

Confidential files are not inlined in the public YAML. The package directories are:

| Path | Visibility |
| --- | --- |
| `challenge.yaml` | Public fields only when exported to a candidate |
| `README.md` | Public |
| `starter/` | Public |
| `setup/` | Confidential, applied by the provider, not shown as the answer |
| `tests/` | Confidential. Public sample tests, if any, live in `starter/tests` or `tests/public` and are copied into the workspace on purpose |
| `policies/` | Confidential |
| `solutions/` | Confidential |

A full author export includes confidential paths and is available only with `challenges.solutions.read`. A candidate export and a workspace mount omit confidential paths. The import service classifies paths by directory, not by a flag inside the archive that the archive author can flip. A file under `solutions/` is confidential even if a manifest field says public.

The CLI, when it exists, will provide `init`, `validate`, `test` against a local provider, `package`, `publish`, and `export`. Phase 3 implements `init`, `validate`, `package`, and API import first. Local test depends on a provider and ships with the challenge types that need it.

Randomized variants are multiple `spec.variants[]` entries in one package. At attempt start the engine selects one variant using a seed stored in the snapshot and then treats it as the frozen config. Variants are Phase 3.

## 7. Versioning rules

- The integer `version_number` on the database row is the attempt's pin.
- The package `metadata.version` is a semantic version for humans. Import maps it to the next integer version and stores the semver inside `configuration` metadata.
- Editing a published package means a new version, never a force-push that rewrites the published digest.
- Attempts store `content_digest`. A support tool can detect a storage corruption if the live row's digest changes despite the trigger. The trigger is the control; the digest is the evidence.

## 8. Authoring workflow

1. Create a draft of a known type.
2. Attach skills, tags, criteria, and assets.
3. Preview the public projection.
4. Move to `in_review` if the organization uses review. A single-admin organization may grant the same person `challenges.write` and `challenges.publish`; the states still exist so a four-eyes process can be adopted without a migration.
5. Publish.
6. Assemble templates only from published ids.

Review comments are Phase 1 notes on the draft using the audit log plus an optional `review_note` column if the UI needs it. A full comment thread is not a Phase 1 requirement.

## 9. Failure and abuse

| Case | Behavior |
| --- | --- |
| Unknown type | 422, nothing stored |
| Publish of invalid config | 422, version stays `in_review` or `draft` |
| Candidate fetches a draft id | 404 |
| Candidate fetches confidential asset id | 404 |
| Archive of a version used by an open event | Allowed. Open attempts keep the snapshot. New templates cannot add an archived version. |
| Import zip path traversal | Reject the package. Entries must be relative and must not contain `..`. |
