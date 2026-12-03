# Project 052 — Automated CI/CD Pipeline

The laboratory packages a versioned standard-library HTTP sample as a reproducible zipapp, records a SHA-256 manifest and exact commit, verifies the artifact in a separate staging job, and performs digest-confirmed promotion and rollback in a third job. Controlled release state is confined to an owned scratch directory and protected by a file lock. HTTP smoke checks observe the selected release before and after rollback.

See [verification.md](verification.md) for measured tests, coverage, dependency audit and publication status, and [demo.txt](demo.txt) for sanitized real operational output. The recorded CI demonstration uses the exact published source SHA; all three artifact-transfer jobs passed. The final release SHA and matching workflow are anchored by the batch checkpoint.

The baseline and candidate are deliberate versioned fixtures from the same source commit. This proves artifact delivery mechanics without claiming a historical release or production deployment. The standard-library server binds loopback, and no Python backend is hosted on GitHub Pages. Hashes detect corruption; trusted repository source and matching CI transport remain prerequisites for executing artifacts.

Personal documentation review, code walkthrough and an independent change remain pending. Do not mark Completed. The artifact-backed canary challenge is reserved and unimplemented.

Evidence-based draft résumé bullet, valid after matching CI verification: “Built a three-job GitHub Actions delivery pipeline that transfers immutable Python artifacts, verifies SHA-256 and version metadata, stages real HTTP smoke checks, and demonstrates serialized promotion and rollback with negative quality-gate tests.”
