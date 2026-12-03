# Verification record

The application package has no third-party production dependency. Development tooling is fully version/hash locked; the tooling audit is reported separately. No container or cloud deployment is claimed.

The automated tests execute actual Ruff and pytest failures in owned temporary fixtures, deterministic package comparison, artifact corruption/truncation checks, version/commit mismatches, archive/path safeguards, staging HTTP, confirmation checks, failed-attestation rejection, promotion serialization, two promotions and rollback with HTTP verification.

Application and delivery subprocess execution is not automatically included in the in-process coverage report. Overall line coverage therefore understates code exercised through real zipapp HTTP calls; the precise report remains the measured value, not an inferred higher percentage. CLI/demo code is also exercised separately by the recorded terminal demonstration.

## Runtime and cleanup evidence

`docs/demo.txt` records actual local promotion and rollback results. Its all-`a` commit SHA is explicitly synthetic test metadata. Every smoke starts a separate process on an ephemeral loopback port and terminates/waits for that process. The demo's final record proves removal of its generated scratch release directory. Ordinary unit-test fixtures remain in ignored `.scratch/pytest` for inspection.

The CI workflow must pass all three jobs on the exact published commit before the project is classified Implemented. A unit-test pass alone is not a verified CI/CD run. Artifact filenames include that exact SHA; stage and promotion compare the embedded commit to `GITHUB_SHA`.

No image/configuration scan applies because no container image or infrastructure configuration is built. SHA-256 integrity checks are not vulnerability scans, digital signatures or untrusted-code sandboxing. The HTTP server is for local synthetic demonstrations only.

## Executed local results — 2026-12-03

- Python 3.12.2 on macOS arm64: hash-locked installation and dependency consistency passed.
- Ruff lint and formatting: passed.
- Pytest: **28 passed**, including real failed lint/test gate subprocesses, a deliberately unhealthy HTTP staging artifact, unchanged active state after corrupted rollback rejection, and actual staging/promotion/rollback requests.
- Measured in-process line coverage: **64.24% overall** (221/344 statements), **90.78%** for the delivery core. Subprocess HTTP and standalone CLI/demo execution is verified separately and not included in that percentage.
- Tooling dependency audit: **0 known vulnerabilities** among 33 distributions with pip-audit 2.10.1. Production zipapp dependencies: standard library only.
- Real local demo: baseline 1.0.0 → candidate 1.1.0 → rollback 1.0.0; every selected artifact returned expected HTTP metadata. Its generated release scratch directory was removed; process cleanup completed within deadlines.
- Final exact-commit GitHub Actions publication verification: pending root release verification.
