import argparse
import sys

from .delegated_auth import DelegatedCredentials


def main(argv=None):
    parser = argparse.ArgumentParser(description="Benchling browser login for the local backend")
    parser.add_argument("command", choices=("login", "logout"))
    args = parser.parse_args(argv)
    try:
        credentials = DelegatedCredentials.from_env()
        if args.command == "login":
            credentials.login()
        else:
            credentials.store.delete(credentials.scope)
            print("Local session removed. This does not revoke consent in Benchling.")
        return 0
    except (ValueError, OSError) as exc:
        print(f"Authentication failed: {exc}", file=sys.stderr)
        return 1
