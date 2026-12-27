#!/usr/bin/env python3
"""Builds a throwaway copy of the Compose stack, tests it, then removes it.

Usage (from anywhere): python infra/scripts/verify_stack.py
Needs Docker with Compose. Uses its own project name, so your data is untouched.
"""

import base64
import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PORT = os.environ.get("VERIFY_PORT", "8089")


def main() -> int:
    env = {
        **os.environ,
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
        "OWNER_DB_PASSWORD": secrets.token_urlsafe(24),
        "APP_DB_PASSWORD": secrets.token_urlsafe(24),
        "MFA_ENCRYPTION_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
        "HTTP_PORT": PORT,
        "SMOKE_EMAIL": "smoke@example.com",
        "SMOKE_PASSWORD": secrets.token_urlsafe(24),
    }
    env["SUPER_ADMIN_PASSWORD"] = env["SMOKE_PASSWORD"]

    with tempfile.TemporaryDirectory() as tmp:
        empty = Path(tmp) / "empty.env"
        empty.touch()  # stops a developer's .env from leaking into this run
        compose = ["docker", "compose", "-p", "filmshield-verify", "--env-file", str(empty)]
        compose += ["-f", str(ROOT / "infra" / "compose" / "local.yml")]

        def run(*args: str, **kwargs):
            return subprocess.run([*compose, *args], env=env, check=True, **kwargs)

        def psql_must_fail(sql: str) -> None:
            command = "PGPASSWORD=$APP_DB_PASSWORD psql -h 127.0.0.1 -U filmshield_app"
            command += f' -d filmshield -c "{sql}"'
            result = subprocess.run(
                [*compose, "exec", "-T", "db", "sh", "-c", command],
                env=env,
                capture_output=True,
                text=True,
            )
            refused = result.returncode != 0 and (
                "permission denied" in result.stderr or "must be owner" in result.stderr
            )
            print(("PASS " if refused else "FAIL ") + f"app database role cannot run: {sql}")
            if not refused:
                print(result.stdout, result.stderr)
                raise SystemExit(1)

        try:
            run("down", "-v", "--remove-orphans")
            run("up", "--build", "-d", "--wait", "--wait-timeout", "300")
            run(
                "exec",
                "-T",
                "-e",
                "SUPER_ADMIN_PASSWORD",
                "api",
                "python",
                "manage.py",
                "create_super_admin",
                env["SMOKE_EMAIL"],
            )
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "infra/scripts/smoke_test.py"),
                    f"http://localhost:{PORT}",
                ],
                env=env,
                check=True,
            )
            run("exec", "-T", "api", "python", "manage.py", "verify_audit_log")
            sample = "apps/catalogue/tests/sample_wikidata.json"
            run("exec", "-T", "api", "python", "manage.py", "import_films", "--file", sample)
            print("PASS film import works")
            ping = ["exec", "-T", "worker", "celery", "-A", "config", "inspect", "ping"]
            for attempt in range(10):
                if subprocess.run([*compose, *ping], env=env).returncode == 0:
                    print("PASS background worker answers")
                    break
                time.sleep(3)
            else:
                print("FAIL background worker does not answer")
                return 1
            running = run("ps", "--status", "running", "--services", capture_output=True, text=True)
            if "beat" not in running.stdout.split():
                print("FAIL scheduler is not running")
                return 1
            print("PASS scheduler is running")
            psql_must_fail("DELETE FROM audit_auditlog")
            psql_must_fail("ALTER TABLE audit_auditlog DISABLE TRIGGER USER")
            keys = run("exec", "-T", "redis", "redis-cli", "dbsize", capture_output=True, text=True)
            if keys.stdout.strip().split()[-1] == "0":
                print("FAIL Django did not write to Redis")
                return 1
            print("PASS rate limits are stored in Redis")
            print("\nSTACK VERIFIED")
            return 0
        except (subprocess.CalledProcessError, SystemExit) as error:
            print(f"\nSTACK VERIFICATION FAILED: {error}")
            subprocess.run([*compose, "logs", "--tail", "80"], env=env)
            return 1
        finally:
            subprocess.run([*compose, "down", "-v", "--remove-orphans"], env=env)


if __name__ == "__main__":
    sys.exit(main())
