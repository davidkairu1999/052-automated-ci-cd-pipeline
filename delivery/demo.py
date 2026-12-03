"""Bounded actual staging, promotion and rollback demonstration."""

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from delivery.core import (
    ROOT,
    build,
    owned,
    promote,
    read_json,
    rollback,
    smoke,
    smoke_active,
    write_json,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--commit", required=True)
    parser.add_argument("--existing-bundles", action="store_true")
    args = parser.parse_args()
    scratch = owned(ROOT / ".scratch")
    scratch.mkdir(exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix="delivery-demo-", dir=scratch))
    records = []

    def record(name, value):
        item = {"step": name, "result": value}
        records.append(item)
        print(json.dumps(item, sort_keys=True), flush=True)

    try:
        release_root = temporary / "release"
        for version, directory in [("1.0.0", "baseline"), ("1.1.0", "candidate")]:
            bundle = ROOT / "dist" / directory if args.existing_bundles else temporary / directory
            attestation = ROOT / "evidence" / f"stage-{version}.json"
            if not args.existing_bundles:
                build(bundle, version, args.commit)
                write_json(attestation, smoke(bundle, version, args.commit))
            manifest = read_json(bundle / "manifest.json")
            result = promote(
                release_root,
                bundle,
                attestation,
                version,
                args.commit,
                manifest["sha256"],
            )
            record(
                "promoted", {"version": result["active"]["version"], "sha256": manifest["sha256"]}
            )
            record("active HTTP smoke", smoke_active(release_root))
        result = rollback(release_root)
        assert result["active"]["version"] == "1.0.0"
        record(
            "rollback", {"version": result["active"]["version"], "operation": result["operation"]}
        )
        record("rollback HTTP smoke", smoke_active(release_root))
        write_json(ROOT / "evidence" / "release-status.json", result)
    finally:
        shutil.rmtree(temporary)
        record("owned scratch cleanup", {"remaining": temporary.exists()})
        write_json(ROOT / "evidence" / "delivery-demo.json", {"records": records})


if __name__ == "__main__":
    main()
