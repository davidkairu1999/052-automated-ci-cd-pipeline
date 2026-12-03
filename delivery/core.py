"""Verified artifact delivery, with all writable state confined to this checkout."""

import fcntl
import hashlib
import json
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEMBERS = {"__main__.py", "sample.py", "release.json"}
ENTRYPOINT = b"""import json, sys, zipfile
from sample import main
with zipfile.ZipFile(sys.argv[0]) as archive:
    main(json.loads(archive.read("release.json")))
"""


class ReleaseError(ValueError):
    pass


def owned(path, scratch=False):
    path = Path(os.path.abspath(path))
    base = ROOT / ".scratch" if scratch else ROOT
    if path == base or not path.is_relative_to(base):
        raise ReleaseError("path must be a child of the owned checkout/scratch root")
    for current in [path, *path.parents]:
        if current == ROOT.parent:
            break
        if current.is_symlink():
            raise ReleaseError("symlinks are not allowed")
    if not path.resolve().is_relative_to(base):
        raise ReleaseError("path escapes its owned root")
    return path


def metadata(version, commit):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ReleaseError("version must be numeric major.minor.patch")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ReleaseError("commit must be a lowercase 40-character Git SHA")
    return {"version": version, "commit": commit}


def read_json(path):
    path = owned(path)
    if path.stat().st_size > 8192:
        raise ReleaseError("JSON document exceeds size bound")
    try:
        result = json.loads(path.read_text())
    except (ValueError, UnicodeError) as error:
        raise ReleaseError("invalid JSON document") from error
    if not isinstance(result, dict):
        raise ReleaseError("JSON object required")
    return result


def write_json(path, value):
    path = owned(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".state-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def build(destination, version, commit):
    destination = owned(destination)
    data = metadata(version, commit)
    # Exclusive creation prevents silent replacement of an existing release.
    destination.mkdir(parents=True, exist_ok=False)
    artifact = destination / "application.pyz"
    sources = {
        "__main__.py": ENTRYPOINT,
        "sample.py": owned(ROOT / "sample.py").read_bytes(),
        "release.json": json.dumps(data, sort_keys=True, separators=(",", ":")).encode(),
    }
    with zipfile.ZipFile(artifact, "x", compression=zipfile.ZIP_STORED) as archive:
        for name, content in sorted(sources.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content)
    manifest = {
        "schema": 1,
        "artifact": "application.pyz",
        "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
        "size": artifact.stat().st_size,
        **data,
    }
    write_json(destination / "manifest.json", manifest)
    return manifest


def verify(bundle, expected_version, expected_commit, expected_sha=None):
    bundle = owned(bundle)
    artifact = owned(bundle / "application.pyz")
    manifest = read_json(bundle / "manifest.json")
    expected = metadata(expected_version, expected_commit)
    if set(manifest) != {"schema", "artifact", "sha256", "size", "version", "commit"}:
        raise ReleaseError("manifest fields mismatch")
    if (
        type(manifest["schema"]) is not int
        or manifest["schema"] != 1
        or manifest["artifact"] != "application.pyz"
    ):
        raise ReleaseError("unsupported manifest")
    if any(manifest[key] != value for key, value in expected.items()):
        raise ReleaseError("expected version or commit mismatch")
    if type(manifest["size"]) is not int or not 0 < manifest["size"] <= 1_000_000:
        raise ReleaseError("artifact size out of bounds")
    if artifact.stat().st_size != manifest["size"]:
        raise ReleaseError("artifact size mismatch")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    if digest != manifest["sha256"] or (expected_sha is not None and digest != expected_sha):
        raise ReleaseError("artifact SHA-256 mismatch")
    try:
        with zipfile.ZipFile(artifact) as archive:
            entries = archive.infolist()
            if len(entries) != len(MEMBERS) or {item.filename for item in entries} != MEMBERS:
                raise ReleaseError("unexpected or duplicated archive members")
            if any(
                item.file_size > 100_000 or item.compress_type != zipfile.ZIP_STORED
                for item in entries
            ):
                raise ReleaseError("unsupported archive encoding or size")
            if json.loads(archive.read("release.json")) != expected:
                raise ReleaseError("embedded release metadata mismatch")
    except (zipfile.BadZipFile, ValueError, UnicodeError) as error:
        raise ReleaseError(str(error)) from error
    return manifest


def smoke(bundle, version, commit, expected_sha=None):
    manifest = verify(bundle, version, commit, expected_sha)
    # Only verified packages created by this lab's trusted build are executable.
    process = subprocess.Popen(
        [sys.executable, str(Path(bundle) / "application.pyz"), "--port", "0"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={"PATH": os.environ.get("PATH", ""), "PYTHONNOUSERSITE": "1"},
    )
    try:
        deadline = time.monotonic() + 10
        announcement = b""
        while b"\n" not in announcement:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([process.stdout], [], [], remaining)[0]:
                raise ReleaseError("staging startup deadline exceeded")
            chunk = os.read(process.stdout.fileno(), 1024)
            if not chunk or len(announcement) + len(chunk) > 1024:
                raise ReleaseError("invalid staging startup announcement")
            announcement += chunk
        address = json.loads(announcement.split(b"\n", 1)[0])
        if address.get("host") != "127.0.0.1" or type(address.get("port")) is not int:
            raise ReleaseError("invalid staging listener")
        base = f"http://127.0.0.1:{address['port']}"
        checks = {}
        for path in ["/health", "/version", "/hello?name=Delivery"]:
            with urllib.request.urlopen(base + path, timeout=3) as reply:
                body = reply.read(8193)
                if len(body) > 8192:
                    raise ReleaseError("staging response exceeds size bound")
                checks[path] = {"status": reply.status, "body": json.loads(body)}
        expected = metadata(version, commit)
        if checks["/version"]["body"] != expected:
            raise ReleaseError("staging version mismatch")
        if checks["/health"]["body"] != {"status": "ok", **expected}:
            raise ReleaseError("staging health mismatch")
        if checks["/hello?name=Delivery"]["body"] != {
            "message": "Hello, Delivery!",
            "version": version,
        }:
            raise ReleaseError("staging functional smoke failed")
        return {
            "schema": 1,
            "result": "PASS",
            "sha256": manifest["sha256"],
            **expected,
            "checks": checks,
        }
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        process.stdout.close()


@contextmanager
def locked(root):
    root = owned(root, scratch=True)
    root.mkdir(parents=True, exist_ok=True)
    lock_path = owned(root / ".promotion.lock", scratch=True)
    with lock_path.open("a") as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ReleaseError("promotion already in progress") from error
        try:
            yield root
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def state(root):
    return read_json(owned(root, scratch=True) / "active.json")


def promote(root, bundle, attestation, version, commit, confirm_sha):
    manifest = verify(bundle, version, commit, confirm_sha)
    if not confirm_sha or len(confirm_sha) != 64:
        raise ReleaseError("explicit artifact digest confirmation required")
    attested = read_json(attestation)
    for key, value in {
        "schema": 1,
        "result": "PASS",
        "sha256": manifest["sha256"],
        "version": version,
        "commit": commit,
    }.items():
        if attested.get(key) != value:
            raise ReleaseError("successful matching staging attestation required")
    with locked(root) as directory:
        package = owned(directory / "releases" / manifest["sha256"], scratch=True)
        package.parent.mkdir(exist_ok=True)
        if not package.exists():
            temporary = Path(tempfile.mkdtemp(prefix=".candidate-", dir=package.parent))
            try:
                for name in ["application.pyz", "manifest.json"]:
                    shutil.copyfile(owned(Path(bundle) / name), temporary / name)
                verify(temporary, version, commit, confirm_sha)
                temporary.rename(package)
            finally:
                if temporary.exists():
                    shutil.rmtree(temporary)
        verify(package, version, commit, confirm_sha)
        smoke(package, version, commit, confirm_sha)
        existing = state(directory) if (directory / "active.json").exists() else None
        previous = existing["active"] if existing else None
        if previous and previous["sha256"] == manifest["sha256"]:
            return existing
        result = {"active": manifest, "previous": previous, "operation": "promote"}
        write_json(directory / "active.json", result)
        return result


def rollback(root):
    with locked(root) as directory:
        old = state(directory)
        previous = old.get("previous")
        if not previous:
            raise ReleaseError("no previously verified artifact to roll back to")
        package = directory / "releases" / previous["sha256"]
        verify(package, previous["version"], previous["commit"], previous["sha256"])
        smoke(package, previous["version"], previous["commit"], previous["sha256"])
        result = {"active": previous, "previous": old["active"], "operation": "rollback"}
        write_json(directory / "active.json", result)
        return result


def smoke_active(root):
    active = state(root)["active"]
    return smoke(
        Path(root) / "releases" / active["sha256"],
        active["version"],
        active["commit"],
        active["sha256"],
    )
