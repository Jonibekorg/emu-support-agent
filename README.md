# EMU Express support agent

[![CI](https://github.com/Jonibekorg/emu-support-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Jonibekorg/emu-support-agent/actions/workflows/ci.yml)

A support website that answers customer questions from the public documents of EMU Express, a delivery
service in Uzbekistan, and shows the source of every answer. When it cannot answer, it opens a ticket
for a human.

> Student project, not an official EMU Express service. [PLAN.md](PLAN.md) has the steps, and the reason
> for every decision.

- Customers ask in Uzbek (Latin or Cyrillic), Russian or English, and can ask follow-up questions.
- Facts come only from the documents. A number like [2] opens the exact passage.
- Admins log in to manage documents, read conversations, close tickets and see the cost of the AI.
- **Result: 23 of 25 good answers** in our evaluation. See [Results](#results) and [Limits](#limits).

## Live links

- Website: https://emu-support-agent.vercel.app
- Backend health check: https://emu-support-api.onrender.com/health

The free backend sleeps after about 15 minutes without visitors, so the first visit can take a minute.

## Architecture

```mermaid
flowchart LR
    browser([Browser of a customer or admin]) -- page --> web[Next.js on Vercel]
    browser -- chat and admin API --> api[FastAPI on Render]
    api --> db[(Neon Postgres + pgvector)]
    api --> ai[Gemini API]
```

The browser calls the backend directly. Through Vercel, all customers would share one address, and the
message limit counts addresses.

**Adding a document** (only admins): get the text of a PDF, a web page or a text file, split it into
chunks of at most 800 characters, make an embedding for each chunk, and save both in Postgres.

**Answering a message:**

1. The backend checks the message limit of the visitor and the daily budget.
2. Our code chooses the answer language, and the AI gets the last messages of the conversation.
3. The AI must first use a tool: `search_documents` finds the 5 closest chunks, `calculate_prices` adds up
   domestic prices in our code, and `create_ticket` passes the question to a human.
4. After at most 4 AI calls and 2 searches it writes the answer, which the page shows piece by piece.
5. Our code removes every source number that does not exist, and saves the answer with its passages.

| Part | Where |
|---|---|
| Agent loop, prompt and tools | [backend/app/agent.py](backend/app/agent.py) |
| All calls to Gemini | [backend/app/ai.py](backend/app/ai.py) |
| Search | [backend/app/search.py](backend/app/search.py) |
| Reading, splitting and saving documents | [backend/app/ingest](backend/app/ingest) |
| Limits and budget | [backend/app/limits.py](backend/app/limits.py) |
| Tables | [backend/app/db/models.py](backend/app/db/models.py) |
| Website | [frontend/src](frontend/src) |
| Evaluation and attacks | [eval](eval) |

## Results

[eval/run_eval.py](eval/run_eval.py) asks the 25 questions from [eval/questions.json](eval/questions.json)
and grades the answers with simple rules, without another AI. We also read all answers.

| First evaluation, 31 December 2026 | Good answers |
|---|---|
| **All questions** | **23 of 25** |
| Prices | 6 of 8 |
| Other questions | 12 of 12 |
| Not in the documents: must open a ticket or refuse | 5 of 5 |

An answer took 8.4 seconds on average. This was one round on a copy of the database on our own computer,
and the next round can give other answers. All answers: [evaluation.md](eval/results/evaluation.md).

**We tried one change: one whole chunk for every PDF page. We did not keep it.** It gave 22 of 25. The
goal was to repair a wrong price for documents to Philadelphia, but with whole pages the search did not
find the zone of the United States, and that question was right in 0 of 4 answers. The new round is in
[pdf-pages.md](eval/results/pdf-pages.md), and PLAN.md has the details.

**Prompt injection:** in the last run, 17 of 17 attacks in chat messages and documents were stopped. Two of
them had worked sometimes before we changed the prompt. So they are rare now, not impossible. All
answers: [injection.md](eval/results/injection.md).

## Trade-offs

| We chose | Why | The price |
|---|---|---|
| Our own agent loop, no LangChain | We can explain and test every step | More code of our own |
| Gemini free tier, a small model | Costs nothing | 500 AI calls per day for all, weaker at tables |
| Exact vector search, no index | Never misses the closest chunk, and our collection is small | Slower with very many documents |
| Simple rules as graders | Free, and always the same grade | They can be wrong, so a person must read the answers |
| Hard daily budget | The cost cannot run away | The chat closes when it is used up |
| Only admins add documents | A visitor cannot add a false price | The documents must be updated by hand |
| One language version per page | Copies do not fill the search results | Russian and English answers are translated by the AI |
| Login with a token, not a cookie | Works between Vercel and Render on phones | A harmful script in our page could read it |

## Limits

- **Prices are the weak point.** Always check the source. Two mistakes that we know:
  - Documents to Philadelphia: the answer can say "1,200" instead of 1 200 000 so'm, because the table is cut
    before its last line, "prices in thousands". This was wrong in 3 of 4 answers.
  - It sometimes gives the right rates for a courier, but not the sum.
- **A source number is not a proof.** Our code checks that the passage exists, not that it says the same.
- **The documents contradict each other in some places**, for example about the zone of Andijan. The
  assistant cannot know which one is right.
- **It knows only two documents**, the FAQ and the price card of August 2025. It cannot track a parcel, and
  it does not see changes on emu.uz until an admin adds the document again.
- **About 100 to 200 messages per day** for all visitors together, and 5 per minute and 50 per day for one.
- **A ticket is only saved.** Nobody gets an email or a message: an admin must open the tickets page.
- **A new conversation starts after a reload** of the chat page.
- **Scanned PDFs do not work**, because they contain pictures and no text.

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

## Run the evaluation

This command runs it on the live website. It needs only Python and about 7 minutes, and it leaves 25
conversations and some tickets in the admin pages. The report goes to `eval/results/my-round.md`.

```powershell
python eval/run_eval.py --name my-round
```

### Evaluation key

The evaluation sends 28 messages from one computer, more than a visitor may write in a minute. With a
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

## Put it online

- **Neon:** make a Postgres database and copy its connection string.
- **Render:** New > Blueprint reads [render.yaml](render.yaml). Set `DATABASE_URL`, `FRONTEND_ORIGIN` (the address of
  the website) and `GEMINI_API_KEY`; the blueprint does not ask for the last one, so add it under
  Environment. `EVAL_KEY` is optional. Every start also updates the tables.
- **Vercel:** use the folder `frontend` and set `NEXT_PUBLIC_API_URL` to the address of the backend.
- Then create an admin and add the documents at `/admin`: `https://emu.uz/uz/faq` and
  `https://emu.uz/emu-tarif-kartasi.pdf`.

## Secrets

Keys live only in Render and Vercel settings and in local `.env` files, which Git ignores. If you
search the history for OpenAI-style keys, the only match is the npm package `queue-microtask` in
`package-lock.json`.
