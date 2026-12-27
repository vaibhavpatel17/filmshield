#!/usr/bin/env python3
"""Log in from a terminal and set up MFA, until there is a web page for it.

Usage: python infra/scripts/login.py [http://localhost:8080]
"""

import getpass
import sys

from smoke_test import Client


def main(base: str) -> int:
    client = Client(base)
    credentials = {"email": input("Email: "), "password": getpass.getpass("Password: ")}
    status, body, _ = client.call("POST", "/auth/login", credentials)
    if status != 200:
        print(f"Login failed ({status}): {body}")
        return 1
    if body.get("mfa_required"):
        if body["enrolled"]:
            code = input("6-digit code from your authenticator app: ").strip()
            status, body, _ = client.call("POST", "/auth/mfa/verify", {"code": code})
        else:
            _, setup, _ = client.call("POST", "/auth/mfa/setup")
            print(f"\nAdd an account in your authenticator app with this key: {setup['secret']}")
            code = input("Then type the 6-digit code it shows: ").strip()
            status, body, _ = client.call("POST", "/auth/mfa/confirm", {"code": code})
            if status == 200:
                print("\nRecovery codes (shown once, keep them somewhere safe):")
                print("\n".join(body["recovery_codes"]))
        if status != 200:
            print(f"Code refused ({status}): {body}")
            return 1
    _, me, _ = client.call("GET", "/auth/me")
    client.call("POST", "/auth/logout")
    print(f"\nLogin works: {me['email']} ({me['role']})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"))
