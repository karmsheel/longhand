# longhand

**Ask your whole agent history in one request.**

My Hermes agent has worked for me since May 2026: 1,215 sessions on disk, 48,860 messages, 94.8 million characters of what I asked, what it answered, what it ran and what came back. 753 of those sessions are work between the two of us; 40 more are a FireRed game bot talking to itself. That is about 25 million tokens. Longhand renders the 753 into one readable transcript and puts the whole thing — 2,566,484 tokens — in a single request to SubQ Savant, then answers questions that need the whole record.

The entry is the ablation: the same question set, the same model, the same prompt shape — against BM25 retrieval over the same corpus. Longhand shows where retrieval cannot go, and what a 4M-token window does about it.

## Why not retrieval

The questions are the argument. Counting how many sessions fall before August, finding the longest stretch with no work at all, noticing a request repeated 32 times across 8 months, or saying which month had the fewest sessions — a top-k search over 753 sessions cannot count, subtract, or notice an absence. Ask a model with eight passages to count sessions and it will guess. Ask a model that has all of them and it can look.

## What is in the transcript

Hermes's `state.db` is not a conversation log; it is a machine's inbox. Of 46,837 active rows in the database:

- 9,658 `user` rows were written by a harness, not by me: game-loop prompts for a FireRed role-playing agent, cron-job headers, retry nags ("You just executed tool calls but returned an empty response"), validator rejections, a Cloudroom wrapper with my sentence appended after the closing tag, a Buzz wrapper carrying messages inside nested events, and connection checks ("reply with exactly: pong").
- 15,007 rows are tool outputs — 50.3 million characters of terminal text.

`longhand.scaffold.operator_text` separates what I typed from what the machine said. Every pattern in it was observed in the store; new harness prompts show up as unknown text rather than being quietly passed as mine. On this store it keeps 783 human turns out of 46,837 rows (1.7%).

Then the corpus is built in two named tiers:

| tier | what it keeps | chars | est. tokens |
|---|---|---|---|
| `voice` | my turns, the agent's answers, one diary line per tool call | 2,777,972 | 0.75M |
| `record` | `voice` + the first 400 chars of every tool output + longer caps on long turns | 8,269,689 | 2.24M |

`record` is 8.7% of the raw store by characters. Every human turn is kept in full up to 6,000 characters, every agent answer up to 3,000, every tool call as `~ terminal: <command>` (argument, 90 chars) — what it did, not just that it did something.

## Questions and checking

`longhand.questions` does not invent answers and does not grade by vibes.

- **scored** questions have a gold answer computed from the transcript itself, so it cannot drift from the data: session count, busiest month, longest gap, the most repeated sentence and its count, count before a date, distinct days in a month, quietest month, sessions with no human turn, the first human turn.
- **cited** questions ask for a finding ("where did I tell the agent to stop doing something, and got curt about it?"). An answer passes only if it names a session id that exists in the transcript **and** quotes a span of at least three words that is verbatim in that session's text. A fabricated quote fails.

## Run

```bash
python3 -m longhand stats --tier voice  --out corpus/voice.txt
python3 -m longhand stats --tier record --out corpus/record.txt

# needs SUBQ_API_KEY in the environment or a gitignored .env in the repo
python3 -m longhand.bench --modes retrieval,voice,record --out runs/bench.jsonl --concurrency 3
python3 -m longhand.report runs/bench.jsonl

# ask one question of the whole record and see the JSON answer with citations
python3 -m longhand.ask "What did I keep asking for and never get?"
python3 -m longhand.ask --tier voice "When did I first mention the dashboard?"
```

e.g. `.env`:

```
SUBQ_API_KEY=...
# optional: an OpenAI-compatible proxy/model id instead of https://api.subq.ai/v1 + subq-savant-1.4
SUBQ_BASE_URL=https://api.subq.ai/v1
SUBQ_MODEL=subq-savant-1.4
```

## Results — run 16 December 2026, 09:00–09:28 SAST; three infrastructure failures re-run 18 December

11 questions, the same system prompt, the same model (`subq-savant-1.4`), the same graders. Only the evidence changes. Raw rows (answers, citations, usage) are in `runs/bench_final.jsonl` — gitignored, because the answers quote my history.

| mode | what the model sees | prompt tokens / question | passed | median s |
|---|---|---|---|---|
| retrieval | BM25 top-8 passages | 5,521 (mean) | 2 / 11 | 27.7 |
| voice | the whole voice tier in one request | 826,818 (mean) | 6 / 11 | 67.6 |
| record | the whole record tier in one request | 2,566,484 (mean) | 4 / 11 | 109.5 |

The first pass hit two rate limits and a dropped connection on the record tier, and one retrieval question had not run at deadline. All three were re-run on 18 December with the same question and prompt: two produced answers, and the third (record, `no_human_turns`) has never produced one in four attempts — the connection dropped twice around six minutes, and then two retries (16,000 and 24,000 output tokens) each spent the entire budget on reasoning and returned no visible answer at all. It stands as a fail, and it is the sharpest finding in the table: a counting question over 2.57M tokens can exhaust the model's output budget before it writes a word.

| question | retrieval | voice | record |
|---|---|---|---|
| longest gap with no session | fail | pass | pass |
| first human turn and its date | fail | pass | pass |
| days worked in July 2026 | fail | pass | fail |
| quietest month and its count | fail | pass | pass |
| request I stopped / undid (cited) | pass | pass | fail |
| request I made twice (cited) | pass | pass | pass |
| total sessions and busiest month | fail | fail | fail |
| most repeated sentence and its count | fail | fail | fail |
| sessions before August 2026 | fail | fail | fail |
| sessions with no human turn | fail | fail | no answer |
| what I spent the most sessions on (cited) | fail | fail | fail |

What the run says, without dressing it up:

- **The whole history is usable in one request.** 2,566,484 tokens went into a single Savant call and came back answered in a median 109 seconds.
- **Retrieval cannot answer the counting and absence questions.** All of them failed: "not contained in the passages", or a guess ("8 sessions; busiest month 2026-12"). The two it passed were citation questions, where a top-8 chunk happened to hold the quote.
- **Reading everything is not a guarantee.** Counting 753 sessions out of 2.57M tokens stayed hard: the voice tier answered 739, the record tier ~950 (tool outputs quote `# Session` header lines). "Before August" came back 305 in voice against a gold of 306 — one session apart, scored a fail.
- **The record tier scored below the voice tier** — 4 against 6. More context was not monotonically better: truncating tool outputs to their first 400 characters cut the verbatim quote one cited answer needed, and the tier's size put one counting question beyond the timeout.
- **The citation checker earned its keep.** A record-tier answer quoted my words back to me for a "stop that" finding; the verifier found the sentence was not verbatim in the transcript and failed it.
- **Two questions are ambiguous by construction, and that is a finding, not an excuse.** "Most repeated sentence" was answered correctly by both tiers but counted as 47 (record) and 53 (voice) against a gold of 32 — 32 is the number of my turns that match exactly, and the models counted every mention in the transcript. "Sessions before August" was off by one in voice. Counting is the weak point even when the context is complete.

Total spend: about 35M prompt tokens and 190K completion tokens across the first pass, plus the re-runs — roughly $4.50 of credit, with a dollar wasted on a first pass whose 4,000-token output cap reasoned away the whole budget and returned empty answers. The re-runs were almost free: Savant reported 2,566,400 of 2,566,477 prompt tokens as cache hits.

## Limits, honestly

- The `record` tier is a derivative, not the whole store: tool outputs are cut to their first 400 characters and one prompt's claim about how a tool behaved cannot be checked against a truncated log.
- Agent-only sessions (cron reports, background runs) have no `H:` line; they stay in the transcript, and a question asks how many there are.
- The scaffold filter is literal and store-specific. It will miss a harness prompt this machine has never seen — that is a feature for honesty and a cost for portability.
- Score is over 11 questions, not a benchmark. A pass or fail is one noisy sample; read the detail in `runs/bench.jsonl`.

## Built with

Python standard library only. SubQ Savant (`subq-savant-1.4`) via the OpenAI-compatible endpoint. No frameworks.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Licence

MIT
