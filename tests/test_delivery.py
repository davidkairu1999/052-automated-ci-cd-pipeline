import hashlib
import json
import zipfile

import pytest

from delivery import core
from delivery.quality import run
from sample import response

SHA = "a" * 40


@pytest.fixture
def bundle(tmp_path):
    path = tmp_path / "bundle"
    core.build(path, "1.1.0", SHA)
    return path


def test_reproducible_package(bundle, tmp_path):
    other = tmp_path / "other"
    first = core.verify(bundle, "1.1.0", SHA)
    assert core.build(other, "1.1.0", SHA) == first
    assert (other / "application.pyz").read_bytes() == (bundle / "application.pyz").read_bytes()


def test_exclusive_build(bundle):
    with pytest.raises(FileExistsError):
        core.build(bundle, "1.1.0", SHA)


@pytest.mark.parametrize("version,commit", [("latest", SHA), ("1.0.0", "main"), ("../v1", SHA)])
def test_invalid_build_metadata(tmp_path, version, commit):
    with pytest.raises(core.ReleaseError):
        core.build(tmp_path / "bad", version, commit)


def test_corrupted_artifact_rejected(bundle):
    artifact = bundle / "application.pyz"
    original = artifact.read_bytes()
    artifact.write_bytes(b"!" + original[1:])
    with pytest.raises(core.ReleaseError, match="SHA-256"):
        core.verify(bundle, "1.1.0", SHA)


def test_truncated_artifact_rejected(bundle):
    artifact = bundle / "application.pyz"
    artifact.write_bytes(b"broken")
    with pytest.raises(core.ReleaseError, match="size"):
        core.verify(bundle, "1.1.0", SHA)


@pytest.mark.parametrize("version,commit", [("1.0.0", SHA), ("1.1.0", "b" * 40)])
def test_expected_metadata_mismatch(bundle, version, commit):
    with pytest.raises(core.ReleaseError, match="mismatch"):
        core.verify(bundle, version, commit)


def resign(bundle):
    artifact = bundle / "application.pyz"
    manifest = json.loads((bundle / "manifest.json").read_text())
    manifest.update(
        size=artifact.stat().st_size, sha256=hashlib.sha256(artifact.read_bytes()).hexdigest()
    )
    core.write_json(bundle / "manifest.json", manifest)


def test_embedded_version_mismatch(bundle):
    artifact = bundle / "application.pyz"
    with zipfile.ZipFile(artifact, "w") as archive:
        archive.writestr("__main__.py", core.ENTRYPOINT)
        archive.writestr("sample.py", "")
        archive.writestr("release.json", json.dumps({"version": "9.0.0", "commit": SHA}))
    resign(bundle)
    with pytest.raises(core.ReleaseError, match="embedded"):
        core.verify(bundle, "1.1.0", SHA)


def test_archive_traversal_rejected_without_extraction(bundle):
    with zipfile.ZipFile(bundle / "application.pyz", "a") as archive:
        archive.writestr("../../outside.py", "malicious")
    resign(bundle)
    with pytest.raises(core.ReleaseError, match="archive members"):
        core.verify(bundle, "1.1.0", SHA)


def test_symlink_bundle_rejected(bundle, tmp_path):
    link = tmp_path / "link"
    link.symlink_to(bundle)
    with pytest.raises(core.ReleaseError, match="symlinks"):
        core.verify(link, "1.1.0", SHA)


def test_outside_owned_root_rejected():
    with pytest.raises(core.ReleaseError, match="owned"):
        core.build("/tmp/project052-outside", "1.0.0", SHA)


def test_real_staging_smoke(bundle):
    attestation = core.smoke(bundle, "1.1.0", SHA)
    assert attestation["result"] == "PASS"
    assert attestation["checks"]["/health"]["body"]["status"] == "ok"
    assert all(check["status"] == 200 for check in attestation["checks"].values())


def test_promote_and_rollback_actual_artifacts(bundle, tmp_path):
    root = tmp_path / "release"
    baseline = tmp_path / "baseline"
    baseline_manifest = core.build(baseline, "1.0.0", SHA)
    first_attestation = tmp_path / "first.json"
    core.write_json(first_attestation, core.smoke(baseline, "1.0.0", SHA))
    core.promote(root, baseline, first_attestation, "1.0.0", SHA, baseline_manifest["sha256"])
    assert core.smoke_active(root)["version"] == "1.0.0"
    with pytest.raises(core.ReleaseError, match="previously verified"):
        core.rollback(root)
    second_attestation = tmp_path / "second.json"
    core.write_json(second_attestation, core.smoke(bundle, "1.1.0", SHA))
    manifest = core.verify(bundle, "1.1.0", SHA)
    result = core.promote(root, bundle, second_attestation, "1.1.0", SHA, manifest["sha256"])
    assert result["previous"]["version"] == "1.0.0"
    assert (
        core.promote(root, bundle, second_attestation, "1.1.0", SHA, manifest["sha256"]) == result
    )
    assert core.smoke_active(root)["version"] == "1.1.0"
    assert core.rollback(root)["active"]["version"] == "1.0.0"
    assert core.smoke_active(root)["version"] == "1.0.0"
    before = core.state(root)
    previous_file = root / "releases" / manifest["sha256"] / "application.pyz"
    previous_file.write_bytes(b"!" + previous_file.read_bytes()[1:])
    with pytest.raises(core.ReleaseError, match="SHA-256"):
        core.rollback(root)
    assert core.state(root) == before


def test_unhealthy_staging_app_and_promotion_rejected(bundle, tmp_path):
    # A known synthetic test package, built from our sample with one health change.
    with zipfile.ZipFile(bundle / "application.pyz", "w") as archive:
        archive.writestr("__main__.py", core.ENTRYPOINT)
        source = (
            (core.ROOT / "sample.py").read_text().replace('"status": "ok"', '"status": "unhealthy"')
        )
        archive.writestr("sample.py", source)
        archive.writestr("release.json", json.dumps({"version": "1.1.0", "commit": SHA}))
    resign(bundle)
    with pytest.raises(core.ReleaseError, match="health mismatch"):
        core.smoke(bundle, "1.1.0", SHA)
    manifest = core.verify(bundle, "1.1.0", SHA)
    attestation = tmp_path / "fabricated-stage.json"
    core.write_json(
        attestation,
        {
            "schema": 1,
            "result": "PASS",
            "version": "1.1.0",
            "commit": SHA,
            "sha256": manifest["sha256"],
        },
    )
    with pytest.raises(core.ReleaseError, match="health mismatch"):
        core.promote(tmp_path / "release", bundle, attestation, "1.1.0", SHA, manifest["sha256"])
    assert not (tmp_path / "release" / "active.json").exists()


def test_failed_process_start_rejected(bundle):
    with zipfile.ZipFile(bundle / "application.pyz", "w") as archive:
        archive.writestr("__main__.py", "raise SystemExit(1)\n")
        archive.writestr("sample.py", "")
        archive.writestr("release.json", json.dumps({"version": "1.1.0", "commit": SHA}))
    resign(bundle)
    with pytest.raises(core.ReleaseError, match="startup announcement"):
        core.smoke(bundle, "1.1.0", SHA)


def test_failed_staging_blocks_promotion(bundle, tmp_path):
    manifest = core.verify(bundle, "1.1.0", SHA)
    attestation = tmp_path / "failed.json"
    core.write_json(attestation, {"result": "FAIL"})
    with pytest.raises(core.ReleaseError, match="attestation"):
        core.promote(tmp_path / "release", bundle, attestation, "1.1.0", SHA, manifest["sha256"])
    assert not (tmp_path / "release" / "active.json").exists()


def test_confirmation_and_stale_attestation_rejected(bundle, tmp_path):
    attestation = tmp_path / "stage.json"
    core.write_json(attestation, core.smoke(bundle, "1.1.0", SHA))
    with pytest.raises(core.ReleaseError, match="SHA-256"):
        core.promote(tmp_path / "release", bundle, attestation, "1.1.0", SHA, "0" * 64)
    altered = core.read_json(attestation)
    altered["commit"] = "b" * 40
    core.write_json(attestation, altered)
    with pytest.raises(core.ReleaseError, match="attestation"):
        core.promote(tmp_path / "release", bundle, attestation, "1.1.0", SHA, altered["sha256"])


def test_promotion_lock_serializes(tmp_path):
    with core.locked(tmp_path / "release"), pytest.raises(core.ReleaseError, match="already"):
        with core.locked(tmp_path / "release"):
            pass


def test_actual_lint_gate_failure(tmp_path):
    source = tmp_path / "bad_source.py"
    source.write_text("import os\n")
    assert run(str(source), "unused")["gate"] == "lint"


def test_actual_test_gate_failure(tmp_path):
    source = tmp_path / "clean.py"
    source.write_text("VALUE = 1\n")
    tests = tmp_path / "failing_test.py"
    tests.write_text("def test_intentional_failure():\n    assert False\n")
    result = run(str(source), str(tests))
    assert result == {"status": "FAIL", "gate": "tests", "exit_code": 1}


@pytest.mark.parametrize(
    "path",
    [
        "/hello?name=",
        "/hello?name=a&name=b",
        "/hello?x=y",
        "/hello?name=%3Cscript%3E",
        "/hello?name=" + "x" * 41,
    ],
)
def test_sample_validation(path):
    assert response(path, {"version": "1.1.0", "commit": SHA})[0] == 422


def test_sample_routes():
    meta = {"version": "1.1.0", "commit": SHA}
    assert response("/version", meta) == (200, meta)
    assert response("/health", meta) == (200, {"status": "ok", **meta})
    assert response("/hello", meta)[1]["message"] == "Hello, World!"
    assert response("/missing", meta)[0] == 404
