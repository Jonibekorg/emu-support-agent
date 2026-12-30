# Build plan

One step at a time: build, test, commit, deploy, explain. Deadline: Saturday 2 January 2027, 23:59.

## Wednesday: foundation
- [x] Monorepo, local Postgres with pgvector
- [x] `/health` checks the database, JSON logs, CORS for one origin
- [x] All tables in the first migration
- [x] Hello frontend with a "waking up" state
- [x] CI: lint and tests for backend and frontend
- [ ] Live on Vercel, Render and Neon

## Thursday: the agent
- [ ] Extract text from PDF, text and URL; split it into chunks
- [ ] Embeddings, saved with the chunks; same document twice makes no duplicates
- [ ] Search: top 5 chunks. Test Uzbek and Russian questions early
- [ ] `POST /api/chat`: streaming, tools `search_documents` and `create_ticket`
- [ ] Citations checked by code, with the exact passage
- [ ] Conversation memory for follow-up questions
- [ ] Customer chat page, works on a phone

## Friday: admin, safety, evaluation
- [ ] Admin login with hashed passwords
- [ ] Admin pages: documents, conversations, tickets, usage
- [ ] Rate limit per IP and hard daily budget
- [ ] Prompt injection tests: in a chat message and in a document
- [ ] 25 test questions, 5 of them not answerable
- [ ] `eval/run_eval.py` and the first result table

## Saturday: finish
- [ ] Change one thing, run the evaluation again, compare
- [ ] README: architecture, results, trade-offs, limits
- [ ] No new features after 16:00
- [ ] Run the teacher's checklist on a phone, search the Git history for keys, send

## Decisions
- **No LangChain.** The agent loop is our own code, so every step can be explained.
- **Exact vector search, no index.** Our collection is small; an index is faster but can miss results.
- **Facts come only from a new search.** Chat history helps to understand a question, but a deleted
  document must not be answered from memory.
- **Tickets can start without a contact.** "Let me talk to a human" creates one immediately.
- **Admin conversations keep a copy of the chunks**, so they stay readable after a document is deleted.
