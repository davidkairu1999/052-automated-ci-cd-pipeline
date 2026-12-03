import argparse
import json

from delivery.core import build, promote, rollback, smoke, smoke_active, state, verify, write_json


def main():
    parser = argparse.ArgumentParser(description="Project 052 verified local release delivery")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ["build", "verify", "stage", "promote"]:
        command = commands.add_parser(name)
        command.add_argument("--bundle", required=True)
        command.add_argument("--version", required=True)
        command.add_argument("--commit", required=True)
        if name == "stage":
            command.add_argument("--attestation", required=True)
        if name == "promote":
            command.add_argument("--attestation", required=True)
            command.add_argument("--root", required=True)
            command.add_argument("--confirm-sha", required=True)
    for name in ["rollback", "status", "smoke-active"]:
        command = commands.add_parser(name)
        command.add_argument("--root", required=True)
    args = parser.parse_args()
    if args.command == "build":
        result = build(args.bundle, args.version, args.commit)
    elif args.command == "verify":
        result = verify(args.bundle, args.version, args.commit)
    elif args.command == "stage":
        result = smoke(args.bundle, args.version, args.commit)
        write_json(args.attestation, result)
    elif args.command == "promote":
        result = promote(
            args.root, args.bundle, args.attestation, args.version, args.commit, args.confirm_sha
        )
    elif args.command == "rollback":
        result = rollback(args.root)
    elif args.command == "smoke-active":
        result = smoke_active(args.root)
    else:
        result = state(args.root)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
