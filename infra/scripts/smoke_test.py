#!/usr/bin/env python3
"""HTTP checks against a running stack. Standard library only.

Usage: SMOKE_EMAIL=... SMOKE_PASSWORD=... python smoke_test.py http://localhost:8080
The account must be a Super Admin that has not set up MFA yet.
"""

import base64
import hmac
import http.cookiejar
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.request


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/") + "/api/v1"
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.call("GET", "/auth/csrf")

    def cookie(self, name: str):
        return next((c for c in self.jar if c.name == name), None)

    def call(self, method: str, path: str, body=None, csrf: bool = True):
        headers = {"Content-Type": "application/json"}
        token = self.cookie("csrftoken")
        if csrf and token:
            headers["X-CSRFToken"] = token.value
        data = json.dumps(body or {}).encode() if method != "GET" else None
        request = urllib.request.Request(
            self.base + path, data=data, headers=headers, method=method
        )
        try:
            with self.opener.open(request, timeout=15) as response:
                raw, status, info = response.read(), response.status, response.headers
        except urllib.error.HTTPError as error:
            raw, status, info = error.read(), error.code, error.headers
        is_json = "json" in info.get("Content-Type", "")
        return status, json.loads(raw) if raw and is_json else {}, info


def totp(secret: str, step: int) -> str:
    """RFC 6238 with SHA-1, 30 seconds and 6 digits."""
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), "sha1").digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def check(name: str, ok: bool) -> None:
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        sys.exit(1)


def main(base: str) -> None:
    email, password = os.environ["SMOKE_EMAIL"], os.environ["SMOKE_PASSWORD"]
    credentials = {"email": email, "password": password}

    admin = Client(base)
    status, _, headers = admin.call("GET", "/health/ready")
    check("database and cache are reachable", status == 200)
    check("Nginx sends a content security policy", "Content-Security-Policy" in headers)
    check("Nginx hides its version", "/" not in headers.get("Server", ""))
    check("anonymous request is refused", admin.call("GET", "/auth/me")[0] == 401)
    check(
        "login without CSRF token is refused",
        admin.call("POST", "/auth/login", credentials, csrf=False)[0] == 403,
    )

    status, body, _ = admin.call("POST", "/auth/login", credentials)
    check("password step asks for MFA", status == 200 and body.get("mfa_required") is True)
    check("password alone gives no access", admin.call("GET", "/auth/me")[0] == 401)
    status, body, _ = admin.call("POST", "/auth/mfa/setup")
    check("MFA setup returns a secret", status == 200)
    secret = body["secret"]
    step = int(time.time() // 30)
    status, body, _ = admin.call("POST", "/auth/mfa/confirm", {"code": totp(secret, step)})
    check("MFA confirmation logs in", status == 200)
    recovery = body["recovery_codes"][0]
    check("admin is logged in", admin.call("GET", "/auth/me")[0] == 200)
    session = admin.cookie("sessionid")
    check("session cookie is HttpOnly", session.has_nonstandard_attr("HttpOnly"))
    check(
        "write without CSRF token is refused",
        admin.call("POST", "/users", csrf=False)[0] == 403,
    )

    accounts = {}
    for role in ("investigator", "viewer"):
        account = {"email": f"{role}-{email}", "password": password}
        status, body, _ = admin.call("POST", "/users", {**account, "role": role})
        check(f"admin creates {role}", status == 201)
        accounts[role] = (account, body["id"])

    viewer_login, viewer_id = accounts["viewer"]
    viewer = Client(base)
    viewer.call("POST", "/auth/login", viewer_login)
    check("viewer logs in without MFA", viewer.call("GET", "/auth/me")[0] == 200)
    check("viewer cannot list users", viewer.call("GET", "/users")[0] == 403)

    investigator = Client(base)
    status, body, _ = investigator.call("POST", "/auth/login", accounts["investigator"][0])
    check("investigator must set up MFA", body.get("enrolled") is False)
    _, body, _ = investigator.call("POST", "/auth/mfa/setup")
    code = totp(body["secret"], int(time.time() // 30))
    investigator.call("POST", "/auth/mfa/confirm", {"code": code})
    check("investigator logs in with MFA", investigator.call("GET", "/auth/me")[0] == 200)
    check("investigator cannot list users", investigator.call("GET", "/users")[0] == 403)
    check("investigator cannot read audit log", investigator.call("GET", "/audit-logs")[0] == 403)

    admin.call("PATCH", f"/users/{viewer_id}", {"is_active": False})
    check("deactivation ends the session", viewer.call("GET", "/auth/me")[0] == 401)

    check("logout works", admin.call("POST", "/auth/logout")[0] == 204)
    check("logged-out session is dead", admin.call("GET", "/auth/me")[0] == 401)

    again = Client(base)
    again.call("POST", "/auth/login", credentials)
    replay = again.call("POST", "/auth/mfa/verify", {"code": totp(secret, step)})[0]
    check("a used TOTP code is refused", replay == 401)
    status = again.call("POST", "/auth/mfa/verify", {"recovery_code": recovery})[0]
    check("a recovery code logs in", status == 200)
    check("admin can read audit log", again.call("GET", "/audit-logs")[0] == 200)

    guess = Client(base)
    wrong = {"email": f"nobody-{email}", "password": "wrong"}
    codes = [guess.call("POST", "/auth/login", wrong)[0] for _ in range(11)]
    check("repeated bad logins are rate limited", codes[-1] == 429)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080")
