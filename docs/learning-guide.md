# Learning guide

Personal documentation review, code walkthrough and independent modification remain pending. Successful implementation is not evidence of personal mastery.

Read `sample.py`, `delivery/core.py`, `delivery/__main__.py`, `delivery/quality.py`, the delivery tests, `delivery/demo.py`, then `.github/workflows/delivery.yml`. Trace one digest from its build manifest through cross-job artifact transfer, staging, promotion and rollback.

Prediction exercises:

- Predict the first check that fails after changing one artifact byte, changing the manifest version, or adding an archive member.
- Predict whether a failed staging record changes `active.json`.
- Predict the result of rollback before the second promotion.
- Predict whether building the same source/version/commit twice produces matching bytes.
- Predict what two simultaneous promotions do under the nonblocking lock.

Debugging exercises:

- Run the intentional bad-lint and bad-test fixtures and locate the real subprocess exit codes.
- Compare local synthetic commit metadata with an exact CI `GITHUB_SHA` record.
- Find the boundary between integrity verification and trusted-source provenance. Explain what would happen if an attacker could replace both artifact and expected digest.
- Force an owned staging artifact to fail before announcing its listener and verify that no process or active release selection remains.

Interview questions:

1. Why promote an existing artifact instead of rebuilding after staging?
2. What does SHA-256 prove, and what does it not prove?
3. Why compare both manifest metadata and embedded metadata?
4. What conditions must hold before rollback is safe?
5. What is the difference between atomic state selection and a zero-downtime traffic switch?
6. Which GitHub permissions does this pipeline need, and why are broader permissions unnecessary?

Reserved independent challenge — **unimplemented**: add an artifact-backed canary promotion gate with deterministic failure tests. Design the traffic sample, measurable acceptance policy, rejected-state behavior and rollback evidence yourself.
