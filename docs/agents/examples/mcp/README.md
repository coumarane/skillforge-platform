# Inactive MCP examples

No example is activated by this repository. Do not copy into live client configuration or connect without separate owner approval.

GitHub uses the official `/mcp/readonly` endpoint, which restricts the server's tools to reads. The endpoint does not itself limit accessible repositories. The operator must supply an expiring fine-grained token restricted to `coumarane/skillforge-platform`, with only metadata, contents, issues and pull requests read permissions. Never use a broad classic PAT or place a token in a committed file. Read-only access is still capable of exposing confidential data; review the target and output handling.

Claude uses explicit HTTP transport and `${GITHUB_TOKEN}`. Cursor uses `${env:GITHUB_TOKEN}`. Codex uses `bearer_token_env_var`. No external connection smoke test was authorized. Claude 2.1.326 and Codex 0.179.0-alpha.5.1 are installed/version checked; Cursor/Gemini/Copilot runtime compatibility remains unverified. These are tested syntax targets, not a universal client compatibility guarantee.

Context7 is pinned to 2.1.0; Playwright MCP to 0.0.68. npm registry versions/integrity metadata and CLI help startup were checked. `npx` pins direct packages but does not freeze their transitive trees; a reviewed local lockfile/install is required before production-like use. No package is activated automatically. Context7's help command emitted a default CLIENT_IP_ENCRYPTION_KEY warning; configure secrets according to its deployment guidance before any approved connection.

The Playwright example uses headless mode, an isolated profile, browser sandbox, blocked service workers and an explicit development-origin allowlist. Replace the example port with the endpoint allocated to the current worktree. Do not use unrestricted file access, a production browser profile, or `--no-sandbox`.

**The origin allowlist is not a network security boundary and does not constrain redirects.** A separately approved browser environment must enforce egress restrictions with an OS firewall, sandbox network policy or a controlled proxy; the example alone cannot guarantee localhost-only traffic. Do not activate it until that control is verified. Public documentation lookups and browser tooling are separate trust boundaries.

Sources checked during remediation: [GitHub remote MCP](https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md), [Claude transport/configuration](https://code.claude.com/docs/en/mcp), [Cursor interpolation](https://cursor.com/docs/context/mcp), [Codex schema](https://developers.openai.com/codex/config-schema.json). CLI help is additional evidence, not proof of client handshake compatibility.
