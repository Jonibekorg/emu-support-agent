# Build plan

One step at a time: build, test, commit, deploy, explain. Our deadline: Saturday 2 January 2027,
17:00 (the official one is 23:59).

## Wednesday: foundation
- [x] Monorepo, local Postgres with pgvector
- [x] `/health` checks the database, JSON logs, CORS for one origin
- [x] All tables in the first migration
- [x] Hello frontend with a "waking up" state
- [x] CI: lint and tests for backend and frontend
- [x] Live on Vercel, Render and Neon

## Thursday: the agent
- [x] Extract text from PDF, text and URL; split it into chunks
- [x] Embeddings, saved with the chunks; same document twice makes no duplicates
- [x] Pick one language version per page, so copies in uz/ru/en do not fill the top 5
- [x] Search: top 5 chunks. Test Uzbek and Russian questions early
- [ ] `POST /api/chat`: streaming, tools `search_documents` and `create_ticket`
- [ ] Citations checked by code, with the exact passage
- [ ] Conversation memory for follow-up questions
- [ ] Customer chat page, works on a phone

## Friday: admin, safety, evaluation
- [ ] Admin login with hashed passwords
- [ ] Admin pages: documents, conversations, tickets, usage
- [ ] Rate limit per IP (check how Render passes the real address) and hard daily budget
- [ ] Prompt injection tests: in a chat message and in a document
- [ ] 25 test questions, 5 of them not answerable
- [ ] A safe way for the evaluation to pass the rate limit, and for the teacher to run it
- [ ] `eval/run_eval.py` and the first result table

## Saturday: finish
- [ ] Change one thing, run the evaluation again, compare. First idea: start a new chunk at every PDF
      page (see "Price questions" below)
- [ ] README: architecture, results, trade-offs, limits
- [ ] No new features after 12:00
- [ ] Run the teacher's checklist on a phone, search the Git history for keys, send

## Decisions
- **Gemini free tier, if the teacher agrees.** Model code stays in one file, so OpenAI can replace it.
  Check the real daily limit in AI Studio before the final choice.
- **Embedding model: `gemini-embedding-2`.** It has a free tier, reports real token counts (our test
  of `gemini-embedding-001` returned none) and has no shutdown date.
- **Same document = same clean text.** We hash the text, not the file or the address, because the HTML
  of a page can change while its text stays the same.
- **One language version per page: the first one saved stays.** We load the Uzbek pages. We tested 10
  questions, each in Uzbek, Russian and Uzbek Cyrillic, on the FAQ: the right passage was in the top 5
  every time, with the Uzbek page and with the Russian one. With both saved, every top 5 contained
  copies. The rule works for sites that name a main version (`hreflang="x-default"`), as emu.uz does.
  A new version of a saved page is refused until the old one is deleted, so old and new prices never
  mix.
- **Cost is an estimate.** We log real tokens at the paid list price; $0 would make the budget untestable.
- **No LangChain.** The agent loop is our own code, so every step can be explained.
- **Exact vector search, no index.** Our collection is small; an index is faster but can miss results.
- **No minimum similarity.** A question about the weather scored 0.63, and a real one about our phone
  number also 0.63. So the agent must read the passages and decide if the answer is there.
- **Price questions are the weak point.** 12 of 12 general questions found the right passage in the top
  5, but only 5 of 6 about home delivery prices. The PDF table is glued to the page before it, and an
  international price row can rank higher. One chunk per PDF page moved the worst case from place 7 to
  1, but another from 4 to 6, so the evaluation must decide.
- **Facts come only from a new search.** Chat history helps to understand a question, but a deleted
  document must not be answered from memory.
- **Tickets can start without a contact.** "Let me talk to a human" creates one immediately.
- **Admin conversations keep a copy of the chunks**, so they stay readable after a document is deleted.
