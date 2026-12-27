# FilmShield

Internal platform that watches for suspected piracy listings of Kannada films.
It has users, roles, login with MFA, an audit log and (Phase 3, steps 1 and 2) a
film catalogue with release tracking. It does not visit piracy sites or detect
anything yet.

## Verification status

| Check | Status |
| --- | --- |
| 75 tests, lint, migrations, production settings, dependency audit | Passed in GitHub Actions |
| Docker Compose stack (PostgreSQL, Redis, Django, Nginx): build, 27 HTTP checks, audit log and database permissions | Passed in GitHub Actions |
| Secret scan | Passed in GitHub Actions |
| MFA with a phone authenticator app | **Not yet tried** |

Pipeline results are from run 52123326190 on commit `76e4e09`, 27 December 2026.
The film catalogue was added after that run, and its live query to Wikidata has
**not yet been run**.

## Run it with Docker Compose

Needs Docker Desktop (or Docker Engine with Compose) and, for the helper
scripts, Python 3. Run everything from the project root.

1. Create the settings file.

   ```sh
   cp .env.example .env        # Windows PowerShell: copy .env.example .env
   ```

2. Fill in the four values in `.env`. This prints a full set:

   ```sh
   python -c "import base64,os,secrets; [print(f'{n}={secrets.token_urlsafe(32)}') for n in ('DJANGO_SECRET_KEY','OWNER_DB_PASSWORD','APP_DB_PASSWORD')]; print('MFA_ENCRYPTION_KEY='+base64.urlsafe_b64encode(os.urandom(32)).decode())"
   ```

3. Start, create the first account and set up MFA.

   ```sh
   docker compose --env-file .env -f infra/compose/local.yml up --build -d --wait
   docker compose --env-file .env -f infra/compose/local.yml exec api python manage.py create_super_admin you@example.com
   python infra/scripts/login.py
   ```

4. Stop it. Adding `-v` also **deletes the database**.

   ```sh
   docker compose --env-file .env -f infra/compose/local.yml down
   ```

## Film catalogue

The worker imports Kannada films from Wikidata (CC0) every 12 hours. To import
now and list the last 90 days of releases:

```sh
docker compose --env-file .env -f infra/compose/local.yml exec api python manage.py import_films
```

Films released today or in the six days before are in `release_week`. That is
the window monitoring will use. Wikidata misses films and dates, so an
Investigator can add or correct them. A date set by a person is never
overwritten by an import.

## Verify the whole stack

```sh
python infra/scripts/verify_stack.py
```

This builds a separate copy (project `filmshield-verify`, port 8089), runs the
HTTP checks, checks the audit log and database permissions, then deletes that
copy. It does not touch your data. It ends with `STACK VERIFIED` or prints the
container logs. CI runs the same script.

## Run the tests without Docker

Needs Python 3.13 and a PostgreSQL 16 superuser (one test switches a trigger off
to simulate tampering).

```sh
cd backend
python -m venv .venv
. .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements/dev.txt
export POSTGRES_USER=postgres POSTGRES_PASSWORD=yourpassword POSTGRES_DB=postgres
pytest                        # PowerShell: $env:POSTGRES_USER="postgres" etc.
ruff check . && ruff format --check .
```

The lock files are generated on Linux. If `pip` rejects them on Windows, run the
tests in WSL.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| `set it in .env` | A value in `.env` is empty, or `--env-file .env` is missing. |
| Port 8080 is taken | Set `HTTP_PORT=8081` in `.env`, then `python infra/scripts/login.py http://localhost:8081`. |
| `502 Bad Gateway` after rebuilding only `api` | `docker compose --env-file .env -f infra/compose/local.yml restart nginx` |
| Database password refused after editing `.env` | Passwords are set when the volume is first created. `down -v` (deletes data) and start again. |
| `filmshield_app` role does not exist | The first start was interrupted. `down -v` and start again. |
| `429` on login | Rate limit: wait up to an hour, or restart `redis`. |
| Correct 6-digit code refused | Check the clock on phone and computer. A code works once, so wait for the next. |
| Lost authenticator | Use a recovery code, ask another Super Admin, or `docker compose --env-file .env -f infra/compose/local.yml exec api python manage.py reset_mfa you@example.com` |
| Anything else | `docker compose --env-file .env -f infra/compose/local.yml logs --tail 100 api migrate db nginx` |

## Login and roles

Super Admins and Investigators must use MFA (TOTP). A password alone gives them
no access. Viewers log in with a password. Sessions end after 30 minutes idle or
8 hours. Deactivating a user ends their sessions.

| Endpoint | Who |
| --- | --- |
| `GET /api/v1/auth/csrf`, `POST /api/v1/auth/login` | Anyone |
| `POST /api/v1/auth/mfa/setup`, `confirm`, `verify` | After a correct password |
| `POST /api/v1/auth/logout`, `GET /api/v1/auth/me` | Logged in |
| `GET, POST /api/v1/users`, `PATCH /api/v1/users/{id}` | Super Admin |
| `POST /api/v1/users/{id}/mfa/reset` | Super Admin, not on themselves |
| `GET /api/v1/audit-logs` | Super Admin |
| `GET /api/v1/films` (`?status=`, `?q=`), `GET /api/v1/films/{id}` | Logged in |
| `POST /api/v1/films`, `PATCH /api/v1/films/{id}` | Super Admin, Investigator |
| `GET /api/v1/health/live`, `GET /api/v1/health/ready` | Anyone |

Writes need the `csrftoken` cookie's value in the `X-CSRFToken` header. The
token changes after login.

## Design decisions

- **Custom user from the first migration.** Changing it later is very hard in Django.
- **Sessions, not JWT**, so deactivating someone takes effect on their next request.
- **Two database roles.** The application role owns no tables, so it cannot
  switch off the audit protections.
- **Hash-chained audit log.** Makes edits detectable. It cannot detect removal of
  the newest rows: keep a copy of the latest hash elsewhere
  (`python manage.py verify_audit_log` prints it).

## Not done yet

- TLS, staging and production deployment, backups.
- Password change and reset by users.
- Web pages for login and MFA (no QR code yet: type the key into the app).
- The frontend, the site monitoring and the detection.
- Rate limiting is per account and address. Someone can lock another person's
  login for up to an hour by guessing wrongly on purpose.
