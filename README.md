# EMU Express support agent

[![CI](https://github.com/Jonibekorg/emu-support-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Jonibekorg/emu-support-agent/actions/workflows/ci.yml)

A support website that answers customer questions from the public documents of EMU Express, a delivery
service in Uzbekistan, and shows the source of every answer. When it cannot answer, it opens a ticket
for a human.

> Student project, not an official EMU Express service. **In progress:** the customer chat
> and the admin pages work, the evaluation is not built yet. See [PLAN.md](PLAN.md).

## Live links

- Website: https://emu-support-agent.vercel.app
- Backend health check: https://emu-support-api.onrender.com/health

The free backend sleeps after about 15 minutes without visitors, so the first visit can take a minute.

## Architecture

```mermaid
flowchart LR
    customer([Customer or admin]) --> web[Next.js on Vercel]
    web --> api[FastAPI on Render]
    api --> db[(Neon Postgres + pgvector)]
    api --> ai[Gemini API]
```

## Run it locally

You need Python 3.12, Node.js 24 and Docker. Commands are for PowerShell.

Database and backend:

```powershell
docker compose up -d --wait
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --no-access-log --port 8010
```

Frontend, in a second terminal:

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local
npm run dev
```

Open http://localhost:3000. The status should say "Online". For answers, `backend/.env` needs a
`GEMINI_API_KEY`.

## Create an admin

There is no registration page. This command asks for an email and a password (at least 12 characters)
and does not show what you type. Run it again with the same email to change the password.

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.create_admin
```

For the live database add `--online` and paste the Neon connection string when it asks. Then log in at
`/admin`, where you can add and delete the documents that the chat answers from, read the
conversations, close tickets and see what the AI costs.

## Tests

The backend tests need the local database from `docker compose`. No test needs an API key.

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

```powershell
cd frontend
npm test
```

The prompt injection tests need a `GEMINI_API_KEY` and a copy of the database. The top of
[eval/injection_tests.py](eval/injection_tests.py) shows how to run them, and
[eval/results/injection.md](eval/results/injection.md) has the last answers.

## Evaluation key

The evaluation will ask 28 messages from one computer, more than a visitor may write in a minute. With a
secret key it gets its own limit: 10 messages per minute and 100 per day. The daily budget still counts,
and the key opens nothing else: no admin pages, no documents, no tickets.

This command makes a new key. Put it into Render as `EVAL_KEY` (Environment), and give it to the person
who runs the evaluation in a private message, never in Git. To stop an old key, replace it in Render.

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

This command checks the key on the live website. It needs only Python and makes no AI call:

```powershell
python eval/check_key.py
```

## Secrets

Keys live only in Render and Vercel settings and in local `.env` files, which Git ignores. If you
search the history for OpenAI-style keys, the only match is the npm package `queue-microtask` in
`package-lock.json`.
