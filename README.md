# Project 052 — Automated CI/CD Pipeline

A complete artifact-delivery laboratory: quality gates build a deterministic Python zipapp, a separate CI runner verifies and stages that artifact, and a third runner promotes it by explicit digest before demonstrating rollback to a previously verified version.

The application is a small **loopback-only** greeting API with version and commit endpoints. Its distributable `.pyz` package uses only Python 3.12's standard library. No container engine, cloud account, production service, or paid resource is required.

## Reproduce locally

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pytest --cov=delivery --cov=sample --cov-report=term-missing
.venv/bin/pip-audit -r requirements-dev.txt
# After cloning a published commit:
.venv/bin/python -m delivery.demo --commit "$(git rev-parse HEAD)"
```

The demo builds version 1.0.0 and version 1.1.0 from the **same source commit**, stages both over real HTTP on fresh ephemeral loopback ports, promotes each, rolls back to 1.0.0, verifies the selected artifact over HTTP, then removes only its generated scratch release directory. These are explicit release fixtures, not a claim that 1.0.0 came from an earlier Git commit.

The exact initial local demonstration used `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa` as **synthetic test metadata**, because the new repository did not yet have a commit. CI always records the actual `GITHUB_SHA`.

## Inspect individual delivery steps

```sh
COMMIT=$(git rev-parse HEAD)
.venv/bin/python -m delivery build --bundle dist/candidate --version 1.1.0 --commit "$COMMIT"
.venv/bin/python -m delivery verify --bundle dist/candidate --version 1.1.0 --commit "$COMMIT"
.venv/bin/python -m delivery stage --bundle dist/candidate --version 1.1.0 --commit "$COMMIT" --attestation evidence/stage.json
DIGEST=$(.venv/bin/python -c 'import json; print(json.load(open("dist/candidate/manifest.json"))["sha256"])')
.venv/bin/python -m delivery promote --bundle dist/candidate --version 1.1.0 --commit "$COMMIT" --attestation evidence/stage.json --root .scratch/release --confirm-sha "$DIGEST"
.venv/bin/python -m delivery status --root .scratch/release
.venv/bin/python -m delivery smoke-active --root .scratch/release
# Rollback requires a prior successful promotion; the full demo demonstrates it.
.venv/bin/python -m delivery rollback --root .scratch/release
```

Build directories are exclusively created; choose a new path for another build. Release state is confined beneath this checkout's `.scratch` directory. Promotion is serialized with a nonblocking file lock; candidates are copied to temporary owned directories, reverified, smoke tested and atomically selected. A failed verification never changes the active selection. No shell scripts supplied by users are executed.

## CI/CD behavior

[delivery.yml](.github/workflows/delivery.yml) has three dependent jobs:

1. **Build:** hash-locked tooling install, Ruff, automated tests including real failed lint/test gates, tooling audit, deterministic package build and SHA-256 manifests.
2. **Stage:** download the immutable artifact from that run; check expected version/commit, sizes, archive members and digest; run actual HTTP smoke checks; upload a matching staging record.
3. **Promote and rollback:** after both prior jobs succeed, download the same packages and staging records; require the confirmed digest; promote baseline then candidate; exercise both over HTTP; roll back and verify the earlier artifact; preserve evidence and remove scratch runtime state.

Pull requests run build and staging but skip promotion. Pushes to `main` and manually dispatched workflows run the isolated delivery demonstration. Permissions are `contents: read`, actions are pinned by commit SHA, and checkout does not persist credentials. No branch protection is bypassed. A failed quality, audit, build or stage job blocks downstream jobs.

**Trust boundary:** hashes detect corruption and bind the known artifact to expected metadata; they do not authenticate arbitrary code. Staging records are unsigned records from trusted CI jobs. Only execute artifacts built from this trusted repository and downloaded from the matching run. This is not a hostile-code sandbox, signed software supply chain, production deployment, or a backend hosted on GitHub Pages.

## Documentation and boundaries

- [Architecture](docs/architecture.md)
- [Actual verification](docs/verification.md)
- [Sanitized demo](docs/demo.txt)
- [Learning guide](docs/learning-guide.md)
- [Project report](docs/project-report.md)

Manual builds and release records remain under `dist/`, `evidence/` and `.scratch/`; all are ignored. Remove only the specific directories created by your own run when finished. The standard demo performs its own bounded process cleanup and scoped scratch removal. GitHub artifacts expire after 30 days; durable sanitized evidence belongs in the documentation.

Reserved independent challenge: artifact-backed canary promotion with deterministic failure tests — **unimplemented**. Personal review, walkthrough and independent practice remain pending.
