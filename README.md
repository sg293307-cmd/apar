# APAR Portal — NIT Patna

A production-ready Django application that automates the **Annual Performance Assessment Report (APAR)** for NIT Patna technical staff. Evidence is collected through the year (attendance, tasks, fault tickets, quizzes and anonymous feedback), the system **suggests** a word for each of the 12 parameters, the Reporting Officer confirms or overrides it with a written reason, the Reviewing Officer completes Part B, and the official APAR PDF is generated and locked.

Live workflow: **Draft → With Reporting Officer → With Reviewing Officer → Finalized (read-only)**.

---

## Contents

1. [Feature summary](#feature-summary)
2. [Tech stack](#tech-stack)
3. [Project structure](#project-structure)
4. [Quick start (local, SQLite)](#quick-start-local-sqlite)
5. [Demo accounts](#demo-accounts)
6. [PostgreSQL](#postgresql)
7. [Google / Microsoft SSO](#google--microsoft-sso)
8. [Docker + Nginx deployment](#docker--nginx-deployment)
9. [HTTPS / TLS](#https--tls)
10. [Backups and restore](#backups-and-restore)
11. [Tests](#tests)
12. [Security, privacy and DPDP Act 2023](#security-privacy-and-dpdp-act-2023)
13. [Handover checklist](#handover-checklist)
14. [Troubleshooting](#troubleshooting)

---

## Feature summary

- **Roles from an admin-managed table**: Admin, Reporting Officer, Reviewing Officer, Staff and Feedback Giver. Roles are assigned in **Settings → Roles**; they are *never* inferred from an email address.
- **Institutional SSO**: Google and Microsoft via django-allauth, restricted to `@nitp.ac.in` at the provider and server level. Any non-institutional session is logged out by middleware.
- **Staff master data**: APAR items 1–9 (name, father's name, DOB, designation, joining dates, department/lab, permanent/contract, 7th CPC pay level) with admin-only editing.
- **12-parameter rating workspace**: split layout with parameter list, evidence "message" cards, suggested rating and reasoning, word-based rating selector, mandatory override reason, sticky save/submit bar, rotating insights.
- **Evidence modules**: attendance CSV import, task assignment/completion, fault-ticket resolution timing, auto-graded knowledge quizzes, one-time anonymous feedback links + QR codes.
- **Scoring engine**: each source is normalised to 0–100, blended using per-parameter source weights, mapped to **Outstanding ≥ 90, Very Good 75–89, Good 60–74, Average 40–59, Poor < 40**, and rolled into a weighted overall grade.
- **Override audit**: every change records officer, timestamp, old value, new value and reason; django-simple-history tracks all rating/APAR changes.
- **Reviewing Officer Part B**: length of service, overall assessment (Outstanding / Very Good / Good / Satisfactory / Unsatisfactory), communicable remarks, development suggestions, other comments.
- **Report preview + WeasyPrint PDF**: NIT Patna header, employee table, Part A table, Part B, override audit and signature blocks. `PROVISIONAL` watermark until finalised; locked afterwards.
- **Staff privacy**: staff see only their own finalised, communicated remarks. Part A working notes and suggestions stay officer-only.
- **Admin console**: thresholds, parameter weights, academic years, departments and role mappings, with an audit log.
- **Operations**: Docker Compose, Gunicorn, Nginx TLS, WhiteNoise, Sentry, encrypted nightly `pg_dump` backups, restore script, pytest suite.

### Screens

| Screen | URL | Who |
| --- | --- | --- |
| Dashboard | `/` | Everyone |
| Staff list / profile | `/staff/`, `/staff/<id>/` | Officers, Admin; staff see themselves |
| Rating workspace (Part A) | `/staff/apar/<id>/rate/` | Reporting Officer, Admin |
| Evidence hub | `/evidence/` | Officers, Admin |
| Attendance import | `/evidence/attendance/` | Reporting Officer, Admin |
| Tasks / fault tickets | `/evidence/tasks/`, `/evidence/tickets/` | Officers, Admin |
| Feedback campaigns | `/feedback/` | Reporting Officer, Admin |
| Anonymous feedback form | `/feedback/f/<uuid>/` | Public, one-time token |
| Quizzes | `/quiz/` | Staff attempt; officers review |
| Part B review | `/reports/<id>/review/` | Reviewing Officer, Admin |
| Report preview / PDF | `/reports/<id>/`, `/reports/<id>/pdf/` | Officers, Admin; staff only remarks |
| Audit trail | `/reports/<id>/history/` | Officers, Admin |
| Settings | `/settings/` | Admin only |
| Django admin | `/django-admin/` | Superuser |

---

## Tech stack

- Python 3.12+ / Django **5.2 LTS**
- PostgreSQL 16 (SQLite automatically used when `POSTGRES_DB` is unset)
- Django templates + self-hosted Bootstrap 5, HTMX, Chart.js, Space Grotesk and Inter
- WeasyPrint 70 for PDF
- django-allauth 65 (Google / Microsoft OAuth)
- django-simple-history 3 for audit history
- Gunicorn + Nginx, Docker / Docker Compose
- pytest + pytest-django

---

## Project structure

```
apar/
├── config/                 # settings, URLs, WSGI/ASGI, Gunicorn entry
├── accounts/               # User, Department, RoleAssignment, SSO adapters, login/dashboard
├── staff/                  # AcademicYear, Parameter, StaffProfile, APAR, Rating, override log
├── tasks/                  # Task, AttendanceRecord, FaultTicket + CSV import
├── feedback/               # Campaigns, one-time tokens, anonymous responses, QR
├── quiz/                   # Quiz, Question, QuizAttempt (auto-graded)
├── scoring/                # ScoringSettings, AuditEvent, scoring engine, settings screens
├── reports/                # Preview, PDF, Part B review, remarks, audit history
├── templates/              # base, dashboard, staff, evidence, feedback, quiz, reports, settings
├── static/                 # design system, vendored JS/CSS, self-hosted fonts, SVG assets
├── tests/                  # scoring + workflow tests (pytest)
├── nginx/                  # TLS reverse-proxy config
├── scripts/                # entrypoint, backup, restore, self-signed cert
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── requirements-dev.txt
└── .env.example
```

---

## Quick start (local, SQLite)

```bash
cd apar
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env
# Local SQLite: leave the PostgreSQL block commented out.
# Generate a local key, paste it into .env, and set DJANGO_DEBUG=1, ALLOW_DEMO_LOGIN=1.
python3 -c "import secrets; print('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(64))"

python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open <http://127.0.0.1:8000>. The login page lists the seeded demo accounts; clicking one signs you in (only when `ALLOW_DEMO_LOGIN=1`).

> **macOS + WeasyPrint:** `brew install pango libffi`. The project automatically adds Homebrew's `lib` directory to `DYLD_FALLBACK_LIBRARY_PATH`, so PDF downloads work from `runserver` without extra exports.

### Useful commands

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py seed_demo          # idempotent
python manage.py collectstatic
python manage.py createsuperuser
```

---

## Demo accounts

Password for every seeded account: **`AparDemo!2026`**. Demo sign-in is disabled unless `ALLOW_DEMO_LOGIN=1`; turn it off in production.

| Email | Role | Use it to |
| --- | --- | --- |
| `admin@nitp.ac.in` | Admin | Settings, roles, all reports |
| `oic.cs@nitp.ac.in` | Reporting Officer (Dr. Ananya Verma) | Rate Part A, evidence, feedback |
| `oic.ec@nitp.ac.in` | Reporting Officer (Dr. Sanjay Ranjan) | EC department queue |
| `review@nitp.ac.in` | Reviewing Officer (Prof. Ramesh Prasad) | Review and finalise Part B |
| `r.kumar@nitp.ac.in` | Staff (Ravi Kumar) | Staff dashboard, remarks view |
| `feedback.giver@nitp.ac.in` | Feedback Giver | Role example |

The seed creates departments (CS, EC, ME, CE, EE, PH), 8 technical staff profiles, 12 parameters, APARs across all workflow states, attendance, tasks, fault tickets, quiz attempts, feedback campaigns and Part B data.

---

## PostgreSQL

Uncomment the PostgreSQL block in `.env` (or export the same variables); the app switches from SQLite to PostgreSQL automatically when `POSTGRES_DB` is present.

```env
POSTGRES_DB=apar
POSTGRES_USER=apar
POSTGRES_PASSWORD=change-me
POSTGRES_HOST=db          # localhost when running outside Docker
POSTGRES_PORT=5432
```

```bash
python manage.py migrate
python manage.py seed_demo
```

---

## Google / Microsoft SSO

### Google Workspace

1. Google Cloud Console → **APIs & Services → Credentials → Create OAuth client ID** (Web application).
2. Authorised redirect URI: `https://apar.nitp.ac.in/accounts/google/login/callback/`.
3. Restrict the OAuth consent screen to the NIT Patna Workspace (internal).
4. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`.

The app additionally sends `hd=nitp.ac.in` in the auth request and rejects any other hosted-domain claim.

### Microsoft Entra ID

1. Entra ID → **App registrations → New registration**.
2. Redirect URI: `https://apar.nitp.ac.in/accounts/microsoft/login/callback/`.
3. Create a client secret and set `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, and `MICROSOFT_TENANT` (use the NIT Patna tenant ID in production, not `common`).
4. Grant delegated `User.Read`, `openid`, `email`, `profile`.

### Role provisioning

SSO proves identity only. After first sign-in the user lands on **Awaiting role** until an Admin grants a role in **Settings → Roles**. Only `@nitp.ac.in` emails can be granted a role; direct account sign-up is closed.

---

## Docker + Nginx deployment

### 1. Prepare the server

- Ubuntu 22.04/24.04 LTS, 2 vCPU / 4 GB RAM minimum
- Docker Engine 24+ and Compose v2
- DNS `apar.nitp.ac.in` → server IP
- Institutional TLS certificate (or self-signed for evaluation)

### 2. Configure

```bash
git clone https://github.com/sg293307-cmd/apar.git
cd apar
cp .env.example .env
```

Edit `.env`:

```env
DJANGO_SECRET_KEY=<50+ random characters>
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=apar.nitp.ac.in,localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=https://apar.nitp.ac.in
ALLOW_DEMO_LOGIN=0
POSTGRES_DB=apar
POSTGRES_USER=apar
POSTGRES_PASSWORD=<strong password>
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
MICROSOFT_CLIENT_ID=...
MICROSOFT_CLIENT_SECRET=...
SENTRY_DSN=...
```

Generate a secret key:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(64))"
```

### 3. Certificates

```bash
# Evaluation only:
./scripts/make-self-signed-cert.sh

# Production: place the institutional certificate here
#   nginx/certs/fullchain.pem
#   nginx/certs/privkey.pem
```

### 4. Build and run

```bash
docker compose build
docker compose up -d
docker compose exec web python manage.py createsuperuser
# Optional demo data on a staging box only:
# SEED_DEMO=1 docker compose up -d web
docker compose ps
docker compose logs -f web
```

Nginx serves HTTPS on `:443` and redirects `:80`. Static files are collected into a shared volume and served by Nginx with long-lived caching.

### 5. Upgrade procedure

```bash
docker compose exec -T web /app/scripts/backup.sh   # always back up first
git pull
docker compose build web
docker compose up -d
docker compose exec web python manage.py migrate
```

---

## HTTPS / TLS

- Nginx terminates TLS (TLS 1.2/1.3), sends HSTS, `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy` and `Permissions-Policy`.
- Django enables `SECURE_SSL_REDIRECT`, secure session/CSRF cookies and HSTS when `DJANGO_DEBUG=0`.
- `SECURE_PROXY_SSL_HEADER` trusts Nginx's `X-Forwarded-Proto`.
- Renew institutional certificates before expiry and reload: `docker compose exec nginx nginx -s reload`.
- If TLS terminates on a load balancer instead, set `DJANGO_SECURE_SSL_REDIRECT=0` only when that balancer already redirects HTTP.

---

## Backups and restore

Backups are **encrypted custom-format `pg_dump` archives**, checksummed, verified by reading the archive header, and pruned after `BACKUP_RETENTION_DAYS` (default 30).

```bash
mkdir -p backups
chmod 700 backups
```

On a Linux host, the web container runs as **UID/GID 10001**. Give that user ownership of the bind-mounted directory, otherwise `pg_dump` cannot write the archive:

```bash
sudo chown -R 10001:10001 backups
```

Docker Desktop on macOS/Windows maps ownership automatically, so `mkdir`/`chmod` is enough for local evaluation.

Set `BACKUP_HOST_DIR=./backups` (or an encrypted volume path) in `.env`; it is bind-mounted at `/backups` inside the container.

### Encryption keys

Preferred: a GPG public key for the backup custodian. Import it **inside the web container**; the `gnupg_data` volume keeps it across rebuilds:

```bash
docker compose exec -T web gpg --import < backup-custodian-public.asc
```

Then set this in `.env` and restart the web container:

```env
BACKUP_GPG_RECIPIENT=apar-backups@nitp.ac.in
```

Fallback: a passphrase file with mode `0600` inside the persisted GPG volume:

```bash
docker compose exec web sh -c 'umask 077; openssl rand -base64 48 > /home/apar/.gnupg/backup.passphrase'
# .env: BACKUP_GPG_PASSPHRASE_FILE=/home/apar/.gnupg/backup.passphrase
```

Store the private key / passphrase **outside** the application server, in the Institute's sealed escrow. A backup you cannot decrypt is not a backup. With public-key encryption only the public key lives on the server, so the nightly verification checks the archive structure; the quarterly restore drill is the full decrypt-and-read test.

### Nightly schedule

Host crontab entry (02:15 IST daily):

```cron
15 2 * * * cd /opt/apar && docker compose exec -T web /app/scripts/backup.sh >> /var/log/apar-backup.log 2>&1
```

Backups land in `BACKUP_HOST_DIR` on the host. Keep that directory on encrypted storage and replicate it off-site (institutional NAS / object store with versioning).

### Restore drill (quarterly)

On a **staging** server. For public-key backups, temporarily import the custodian's private key into the staging container's GPG volume; remove it afterwards:

```bash
docker compose exec -T web gpg --import < backup-custodian-private.asc
docker compose exec -T web /app/scripts/restore.sh /backups/apar_apar_20270101T021500Z.dump.gpg --confirm
docker compose exec web python manage.py migrate --check
docker compose exec web python manage.py check
```

Then verify: sign-in, one APAR preview, one PDF download, one rating save. Record the drill date and outcome in the handover log.

---

## Tests

```bash
source .venv/bin/activate
pytest
```

The suite covers:

- band boundaries and custom thresholds
- attendance normalisation and late penalty
- weighted overall uses **officer words**, not suggestions
- mandatory override reason and override audit log
- submit requires all parameters; Part A becomes read-only
- Reviewing Officer finalisation locks the APAR
- staff cannot open the rating workspace
- staff see remarks only after finalisation; other staff get 403
- one-time feedback tokens are single-use

For CI, run `python manage.py check`, `python manage.py makemigrations --check --dry-run`, and `pytest`.

---

## Security, privacy and DPDP Act 2023

- **Purpose limitation**: data is used only for staff performance assessment and statutory APAR records.
- **Data minimisation**: feedback is stored without token/identity linkage; only aggregate scores and free-text comments are retained.
- **Consent and notice**: the public feedback form explains anonymity and purpose before submission.
- **Access control**: role-scoped querysets on every staff/APAR/report view; object-level permission checks; staff see only finalised communicated remarks.
- **Audit accountability**: django-simple-history on APAR, Rating, staff, parameter, year and settings models; `AuditEvent` records submissions, finalisation, PDF downloads and administrative changes.
- **Integrity**: CSRF on all forms, autoescaping, no raw SQL, `X-Frame-Options: DENY`, `nosniff`, HSTS, secure cookies. Production refuses to start with a missing, short or placeholder `DJANGO_SECRET_KEY`.
- **Retention**: `DATA_RETENTION_YEARS` (default 7) documents the retention period. Purge campaigns and old evidence under the Records Retention Schedule; APAR records may be retained longer under service rules.
- **Breach response**: Sentry alerts + institutional incident process. Do not enable `send_default_pii`.
- **Data principal rights**: staff may request access/correction through the Establishment section; the remarks page is the access path for finalised APARs.
- **Vendors**: keep PostgreSQL, backups and Sentry in approved locations; execute DPDP-compliant processing agreements.

> This README is operational guidance, not legal advice. Have the Institute's legal/RTI cell review the DPDP notice and retention schedule before go-live.

---

## Handover checklist

- [ ] Production `.env` stored in the Institute password manager; `DJANGO_SECRET_KEY` and DB password rotated from demo values.
- [ ] `ALLOW_DEMO_LOGIN=0`, `DJANGO_DEBUG=0`, real `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.
- [ ] Google/Microsoft OAuth apps owned by an institutional (not personal) account; redirect URIs verified.
- [ ] TLS certificate installed, auto-renewal reminder set, HSTS confirmed.
- [ ] Nightly backup cron active; off-site replication confirmed; restore drill passed and logged.
- [ ] GPG private key / passphrase escrowed with the backup custodian.
- [ ] Sentry project ownership transferred; alert routing tested.
- [ ] Admin roles mapped to at least two named institute officials.
- [ ] Academic year created and active; review deadline entered; parameter weights approved.
- [ ] Staff master data reconciled with the Establishment register.
- [ ] Run `pytest`, `manage.py check --deploy` and a full smoke test (demo login, rate, submit, review, finalise, PDF, CSV import, quiz, feedback token).
- [ ] Records retention schedule and DPDP notice approved by the competent authority.
- [ ] This README, `.env.example` and architecture notes handed to the maintainer with a walkthrough.

---

## Troubleshooting

**PDF returns 503 / "WeasyPrint could not import some external libraries"**
Install Pango. On macOS: `brew install pango libffi` and restart the server (the project adds Homebrew's lib path automatically). On Debian/Ubuntu: `sudo apt install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0`. Docker image already includes them.

**Static assets missing in production**
Run `python manage.py collectstatic --noinput` (the container entrypoint does this). Confirm Nginx mounts the `static_data` volume at `/app/staticfiles` and that `DJANGO_DEBUG=0` so the manifest storage is used.

**`Missing staticfiles manifest entry`**
Collectstatic was skipped after a code change. Rebuild the web image or re-run collectstatic; restart Nginx.

**Login loops back to `/accounts/login/`**
The account has no active role → it is redirected to **Awaiting role**. Grant a role in Settings → Roles. Check the email is `@nitp.ac.in`.

**SSO redirect URI mismatch**
The callback must exactly match `https://<host>/accounts/google/login/callback/` or `https://<host>/accounts/microsoft/login/callback/`, including scheme and trailing slash.

**Database connection refused in Docker**
Wait for the `db` healthcheck; `docker compose logs db`. Ensure `POSTGRES_HOST=db` inside compose and that the password in `.env` matches the existing volume (changing it later requires `ALTER USER`).

---

© NIT Patna. Built for the Establishment / APAR cell. Internal use only.
