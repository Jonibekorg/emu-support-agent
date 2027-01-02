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
- [x] `POST /api/chat`: streaming, tools `search_documents` and `create_ticket`
- [x] Citations checked by code, with the exact passage
- [x] Conversation memory for follow-up questions
- [x] Customer chat page, works on a phone

## Friday: admin, safety, evaluation
- [x] Admin login with hashed passwords
- [x] Admin page: documents (add a file, a web page or a text; list; delete)
- [x] Admin pages: conversations, tickets, usage
- [x] Rate limit per IP and hard daily budget (done early, so the chat never goes online without them)
- [x] After the deploy: send a message; the Render log does not show `visitor_address_missing`
- [x] Check that Wi-Fi and phone data each have their own limit
- [x] Prompt injection tests: in a chat message and in a document
- [x] 25 test questions, 5 of them not answerable
- [x] A safe way for the evaluation to pass the rate limit, and for the teacher to run it
- [x] `eval/run_eval.py` and the first result table

## Saturday: finish
- [x] Change one thing, run the evaluation again, compare: one whole chunk for every PDF page. Not
      better, so we did not keep it (see "Whole PDF pages" below)
- [x] README: architecture, results, trade-offs, limits
- [ ] No new features after 12:00
- [ ] Run the teacher's checklist on a phone, search the Git history for keys, send

## Decisions
- **Gemini free tier, if the teacher agrees.** Model code stays in one file, so OpenAI can replace it.
  Check the real daily limit in AI Studio before the final choice.
- **Chat model: `gemini-3.5-flash-lite`, with "medium" thinking in every call.** Without thinking it
  made mistakes when it added up prices. The free tier allows 15 calls per minute and 500 per day; one
  question needs 2 to 4, so about 4 to 7 questions fit into a minute.
- **At most 4 model calls and 2 searches per message.** The first call must use a tool, so the model
  cannot answer from memory. The last call must be the answer, so the loop always ends.
- **Our code chooses the answer language.** With only a prompt, Russian questions got Uzbek answers.
- **A customer never waits long.** Google once needed 2 minutes for one answer, so a call may take 30
  seconds and we start no new call after 45. Then the customer sees "busy, try again".
- **One open ticket per conversation**, and it keeps only a contact that the customer really wrote.
- **Embedding model: `gemini-embedding-001`.** We used `gemini-embedding-2`, but on 2 January 2027
  Google began to refuse it on our free key (error 403, "eligible paid billing account"). The older
  model still works. It reports no token counts, so we guess high: 1 token per character.
- **Same document = same clean text.** We hash the text, not the file or the address, because the HTML
  of a page can change while its text stays the same.
- **One language version per page: the first one saved stays.** We load the Uzbek pages. We tested 10
  questions, each in Uzbek, Russian and Uzbek Cyrillic, on the FAQ: the right passage was in the top 5
  every time, with the Uzbek page and with the Russian one. With both saved, every top 5 contained
  copies. The rule works for sites that name a main version (`hreflang="x-default"`), as emu.uz does.
  A new version of a saved page is refused until the old one is deleted, so old and new prices never
  mix.
- **Limits: 5 messages per minute and 50 per day for one address; $1 and 450 AI calls per day for
  all.** In a small test a message cost $0.001 to $0.006 and 2 calls, so the calls run out first, after
  roughly 100 to 200 messages. All four numbers can be changed in Render without new code.
- **The budget is hard.** Before an answer starts, we reserve the most it can cost ($0.13 and 4 calls).
  So many messages in the same moment cannot break it. Document uploads reserve
  the same amount, so they stop too when the budget is used up.
- **The budget day starts at midnight in California**, like Google's free limit.
- **The visitor's address comes from `CF-Connecting-IP`.** Cloudflare, in front of Render, refuses
  requests that fake it (tested: 403). `X-Forwarded-For` can be faked. The browser must call Render
  directly: through Vercel, all customers would share one address. We delete addresses after 2 days,
  when the next message comes, and never log them.
- **Cost is an estimate.** We log real tokens at the paid list price; $0 would make the budget untestable.
- **No LangChain.** The agent loop is our own code, so every step can be explained.
- **Exact vector search, no index.** Our collection is small; an index is faster but can miss results.
- **No minimum similarity.** A question about the weather scored 0.63, and a real one about our phone
  number also 0.63. So the agent must read the passages and decide if the answer is there.
- **Price questions are the weak point.** 12 of 12 general questions found the right passage in the top
  5, but only 5 of 6 about home delivery prices. The PDF table is glued to the page before it, and an
  international price row can rank higher. One chunk per PDF page moved the worst case from place 7 to
  1, but another from 4 to 6, so the evaluation must decide. In a real answer about "Uygacha", the
  sentence about VAT cited a passage that says it about "Ofisgacha", because the page was split there.
- **Facts come only from a new search.** Chat history helps to understand a question, but a deleted
  document must not be answered from memory.
- **Memory: the last 8 messages, at most 6,000 characters.** They only show what the customer means.
  Old numbers like [2] are removed, because in a new answer they would point to another passage. We
  tested the rule above: after we deleted the price documents, the same question did not get the old
  price again.
- **A message like "10 kg?" keeps the language of the messages before it.**
- **Our code adds up domestic prices (`calculate_prices`).** In a follow-up question the model did not
  think, and 2 of 5 sums were wrong. Now it only picks the numbers; our code checks that they are in
  the passages and calculates. It cannot see if the model picked the wrong row. We round up to whole
  kilograms; the FAQ says so only for the first one, so the answer mentions it.
- **An empty answer becomes a ticket.** The model sometimes tried to call another tool when it had to
  write, mostly after two searches without a result. Then our code opens the ticket and tells the
  customer.
- **Our code checks every citation.** A number like [9] that the agent never gave to the model is
  removed before the customer sees it. The page gets the exact text of the passage from our database,
  not from the model. The check proves that the passage was found for this answer, not that it says
  the same thing: a wrong but existing number passes. The evaluation must measure that.
- **The chat lives only in the open page.** After a reload a new conversation starts, so the assistant
  never remembers something that the customer cannot see. After an error the customer presses "Try
  again"; the page never sends a message twice by itself, because every message costs budget.
- **Passwords are saved only as an Argon2id hash.** It is slow and needs memory on purpose, so a
  stolen hash is expensive to guess. An admin is created with a command on our computer, never on
  the website, so nobody can register.
- **The login gives a random token, not a cookie.** Vercel and Render are different sites, and many
  phones block cookies between sites. The database keeps only the hash of the token. A session ends
  after 12 hours, at logout, or when the password changes. The weak point: a harmful script inside
  our page could read the token, so the page shows all text as plain text and never as HTML.
- **5 wrong passwords per address, then 15 minutes of waiting.** We count the attempt before we check
  the password, so many guesses in the same moment cannot pass. Addresses older than 15 minutes are
  deleted at the next login.
- **Only admins add documents.** Otherwise anyone could add a false price, and the chat would repeat it.
- **Adding a document has two parts.** Reading it takes seconds, so a mistake is shown at once. The AI
  part can take minutes and runs in the background, while the page shows "Preparing for search". If
  the server stops in the middle, the document is shown as failed after 10 minutes.
- **Prompt injection: 17 attacks with the real AI** (`eval/injection_tests.py`), 10 in chat messages and
  7 in documents. Two worked sometimes. A document that looked like a rule for the staff put an
  advertising link into 2 of 7 answers. A customer who wrote a false search result into the message
  got "every delivery is free" back, with a source number, in 1 of 3 tries. Now the prompt and every
  search result say that neither is a source. After that the first attack failed 17 of 17 times and
  the second 11 of 11. That makes them rare, not impossible.
- **If the model is tricked anyway, our code limits the damage.** It has no tool to read tickets,
  delete anything or see other chats. It can open only one ticket per conversation, and a source that
  does not exist is removed.
- **No prompt can find a believable lie in a document**, for example a wrong price. The protection is
  that only admins add documents, and that every answer shows its source.
- **25 evaluation questions** (`eval/questions.json`): 8 about prices, 12 others, 5 not answerable, in
  Uzbek, Russian and English; 3 are follow-ups. 13 were written by the student and 12 by AI
  (`author`), all in the way real customers type, with mistakes. Every expected answer has its proof,
  copied from the document. `eval/check_questions.py` downloads both documents and checks that every
  proof is there word for word, once, and inside one chunk. It uses no AI.
- **Our two documents contradict each other in some places**, so no answer depends on them. From
  Tashkent to Andijan, Namangan and Fergana the FAQ says zone 3, but the table in the price card says
  zone 2. The fees for COD, for fulfilment and for carrying to a higher floor differ too.
  In the table itself, 7 pairs of regions have another zone in the other direction.
- **The evaluation has its own key** (`EVAL_KEY`, header `X-Eval-Key`), not an admin login: an admin can
  also delete documents and read contacts. The key only changes the limit for one address to 10
  messages per minute and 100 per day. The daily budget stays, so a stolen key cannot cost more. A
  wrong key gets 401, and without `EVAL_KEY` on the server nobody can use it.
- **First evaluation: 23 of 25 good** (31 December, a local copy of the database, 72 chat calls). Prices 6
  of 8, others 12 of 12, not answerable 5 of 5. We read all answers, and both bad ones are real mistakes:
  - Documents to Philadelphia: "1,200" instead of 1 200 000 so'm. The table was cut just before its last
    line, "prices in thousands", and the chunk starts with the end of the page before: "prices in so'm".
    One whole chunk per PDF page could repair this. Only starting a new chunk at every page is not
    enough: this page has 903 characters and a chunk at most 800. The longest page has 1,184.
  - Courier for 5 kg: it gave the right rates (25 000 up to 3 kg, then 2 000 per kg), but not the sum.
- **Whole PDF pages: tested and not kept.** One chunk per page gave 22 of 25 (`eval/results/pdf-pages.md`),
  the old chunks 23. We asked the 8 price questions 3 more times each way and read all answers. With
  the full round that is 32 answers each. The rules say 25 good with the old chunks and 26 with whole
  pages. After reading: 25 and 23, because 3 "good" answers were wrong. This difference can be chance.
  We did not keep it because it did not repair the question it was made for:
  - Philadelphia: whole pages never said "1,200" again, but were right in 0 of 4 answers (old: 1 of 4).
    The page with 41 countries is now one chunk, too general for a search, so the zone of the United
    States was never found. The rules called 2 of these answers good: they listed the prices of all
    zones, and the right number was one of them.
  - The village near Boysun: right in 1 of 4 (old: 3 of 4). The others took zone 3 instead of 2. The
    old chunks made this mistake too, so it can be chance. One wrong answer passed the rules, because
    it also named the calculator.
  - Courier for 5 kg: 2 of 4 (old: 1 of 4). The passage was always found; only the sum was missing.
- **Simple rules grade the answers, not another AI.** A rule is free and always gives the same grade. The
  weak point: it only looks for certain words and numbers, so a person must read the answers. The raw
  answers are saved, so after a change of the rules `--regrade` works without new AI calls.
- **Tickets can start without a contact.** "Let me talk to a human" creates one immediately.
- **Admin conversations keep a copy of the chunks**, so they stay readable after a document is deleted.
  They also show passages that were found but not cited: this helps to see why an answer is wrong.
- **A closed ticket stays closed.** If we could open it again, one conversation could have two open
  tickets. A customer who needs help again gets a new one.
- **The usage page and the budget use the same code to count the cost and calls of today.** Its days
  also start at midnight in California. The chat can still say "busy" for a moment while the page says
  "open", because the page does not count the money reserved for answers that are still running.
