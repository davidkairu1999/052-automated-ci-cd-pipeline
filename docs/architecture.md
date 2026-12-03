# Architecture and decisions

```mermaid
flowchart LR
  Q[Lint + format + tests + audit] --> B[Deterministic zipapp + SHA-256 manifest]
  B --> A[Immutable GitHub Actions artifact]
  A --> S[Separate staging runner]
  S --> H[Loopback HTTP smoke]
  H --> R[Matching staging record]
  A --> P[Separate promotion runner]
  R --> P
  P --> V[Digest confirmation + lock + reverify]
  V --> C[Atomic active / previous release state]
  C --> K[Rollback + HTTP verification]
```

`sample.py` implements `/health`, `/version` and `/hello`. It validates a bounded ASCII query name and returns JSON. The server binds only `127.0.0.1`, prints its selected ephemeral port, and contains no cloud client or third-party runtime dependency.

`delivery/core.py` builds a ZIP_STORED zipapp with exactly three allowlisted members, deterministic timestamps and sorted compact release metadata. The manifest records schema, filename, bytes, SHA-256 digest, semantic version and full Git commit. Verification rejects changed bytes, mismatched expected metadata, embedded metadata mismatch, unexpected/duplicate members, compressed payloads, oversize input and symlink paths; it never extracts an archive.

The staging process starts a verified artifact with a minimal environment. It uses a bounded startup announcement, request deadlines, response-size limits and a terminate/kill cleanup deadline. A successful record binds observed HTTP responses to the expected version, commit and digest. The artifact is executable software, so the caller must trust its source; a digest is not provenance or authorization.

Promotion requires that record and an explicitly supplied digest. Within a nonblocking file lock it installs an immutable digest-named copy, revalidates the copy, runs a new smoke check, and atomically replaces the `active.json` selection while retaining the previous manifest. Rollback revalidates and smoke tests the previous stored artifact before changing selection. This selects local release state; it does not switch production traffic. The demo starts the selected artifact for each post-promotion and post-rollback HTTP proof.

The delivery state and archive artifacts are inside the checkout. No unrelated host directory, credentials, ambient cloud context or public listener is needed. Temporary package copies are cleaned after failure, and the demo removes only its own randomly named scratch directory. The host is assumed not to contain an adversarial concurrent process racing filesystem operations; there is no operating-system sandbox.

CI deliberately uses separate jobs for build, staging and promotion to demonstrate artifact transfer rather than rebuilding at promotion. Pinned actions and scoped built-in GitHub credentials supply artifact transport; no new repository secret is needed. Baseline and candidate versions are explicit fixtures from the same source commit, useful for testing release mechanics without fabricating historical releases.

Sources: [Python zipapp](https://docs.python.org/3.12/library/zipapp.html), [GitHub workflow artifacts](https://docs.github.com/en/actions/using-workflows/storing-workflow-data-as-artifacts), [GitHub workflow permissions](https://docs.github.com/en/actions/writing-workflows/workflow-syntax-for-github-actions#permissions).
