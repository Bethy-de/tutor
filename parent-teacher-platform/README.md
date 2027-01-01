# Temari Bet: parent–teacher matching for Addis Ababa

Parents request a home tutor, an admin approves, the job is posted to a Telegram channel,
teachers apply, pay a 50% first-month commission, and once an admin verifies the money the
family's contact is released to that one teacher.

"Temari Bet" is a placeholder name. Change it in Admin → Settings.

## Architecture

```
Browser (React) ─┐                        ┌─ PostgreSQL
                 ├─ Caddy ─ FastAPI ──────┤    state + outbox
Telegram webhook ┘           │            └─ uploads volume (private)
                             └ services/workflow.py   <- every status change
Worker process ── reads the outbox ── Telegram (channel, admin group, private chats)
```

* `backend/app/services/workflow.py` is the only place statuses change. Web and bot both call it.
  It locks the job row, checks the current status and the admin, and writes the audit entry and
  the outgoing messages in the same transaction.
* Messages are queued in `telegram_notifications` and retried by the worker. Delivery is
  at-least-once, so a crash at the wrong moment can repeat a message.
* Database constraints back the rules: one application per teacher per job, one holder per job,
  one verified payment per bank reference, one active bank account.

## Accounts you must provide

| Credential | Where it comes from |
|---|---|
| Bot token and username | `@BotFather` → `/newbot` |
| Public channel | Create it, add the bot as administrator with "Post" and "Edit messages" |
| Private admin group | Create it, add the bot. Admins must not have "Remain anonymous" on |
| Numeric admin IDs | Each admin's Telegram user ID (see below) |
| Domain with DNS pointing at your server | Needed for HTTPS and the Telegram webhook |

**Finding IDs.** Before starting the app (no webhook set yet), send `/start` to the bot, post a
message in the channel, and send `/hello@YourBot` in the group. Then open
`https://api.telegram.org/bot<TOKEN>/getUpdates` and read `chat.id` and `from.id`.
That URL contains your token, so don't share it or screenshot it.

## Deploy with Docker

```bash
cp .env.example .env
docker compose build
docker compose run --rm --no-deps api python -m app.cli generate-keys   # paste into .env
# edit .env: ENVIRONMENT=production, SITE_ADDRESS, PUBLIC_WEB_URL, TELEGRAM_*, ADMIN_TELEGRAM_IDS
docker compose up -d
docker compose exec api python -m app.cli create-admin
```

Open ports 80 and 443 only. Then, in the admin dashboard:
1. **Bank accounts**: add the real account and mark it active.
2. **Locations**: review the starter list with someone who knows the city.
3. **Telegram**: every item should say "Set", and the failed count should stay 0.
4. Do one full test run with your own phones before inviting anyone.

To try it locally with Docker, keep `ENVIRONMENT=development` and `SITE_ADDRESS=:80`.

## Run without Docker (development)

Needs Python 3.12+, Node 22+, PostgreSQL 16.

```bash
cp .env.example .env          # fill SECRET_KEY and DATA_ENCRYPTION_KEY
cd backend
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.cli demo-data   # fake parents, teacher, bank account; prints the password
python -m app.cli create-admin
uvicorn app.main:app --reload
python -m app.telegram.worker     # second terminal
python -m app.telegram.polling    # third terminal, if you have no public HTTPS URL
cd ../frontend && npm ci && npm run dev    # http://localhost:5173
```

Use polling **or** the webhook, never both (polling removes the webhook).

## Tests

```bash
cd backend && python -m pytest      # needs the TEST_DATABASE_URL database; it is wiped
cd frontend && npm run build        # type check + build
```

## Operating notes

* **Verifying payments.** In the web dashboard or the admin group, you must type the transaction
  reference from the bank's own record. A screenshot alone never assigns a job.
* A teacher who was approved but never pays keeps the job on hold. Use **Withdraw** to free it.
* Web users get Telegram messages only after linking on the Account page. Messages skipped before
  linking are not re-sent; the website always shows the current state.
* **Backups:** `docker compose exec db pg_dump -U ptm ptm > backup.sql`, plus the `uploads` volume,
  plus `DATA_ENCRYPTION_KEY` stored separately. Schema changes: `alembic revision --autogenerate`.

## Security: what is and is not covered

Covered: bcrypt passwords, HttpOnly SameSite cookies, role checks on every endpoint, admin ID and
chat checks on Telegram actions, webhook secret, upload validation with image re-encoding,
rate limits, audit log. Encrypted at rest: request phone and GPS, bank account numbers,
half-finished bot forms.

Not covered, decide before launch:
* Phone numbers are not verified for web sign-ups (no SMS provider). The Telegram flow does verify them.
* Names, account phone numbers and uploaded files are not encrypted by the application. Use disk encryption.
* No "forgot password" by SMS. Users with Telegram linked can sign in through the bot and set a new one.
* No refunds tracking, no automatic expiry of unpaid holds.
* Rate limits are per process; with several API replicas move them to Redis or the proxy.
* Collecting home locations and ID details has legal duties under Ethiopia's Personal Data
  Protection Proclamation. Get local advice, and publish a privacy notice and terms.
* OpenStreetMap's public tiles are for light use. Use a paid or self-hosted provider as traffic grows.
* The interface is English only.
