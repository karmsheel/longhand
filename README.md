# longhand

**Ask your whole agent history in one request.**

My Hermes agent has worked for me since May 2026: 754 sessions, 48,860 messages, 94.8 million characters of what I asked, what it answered, what it ran and what came back. That is about 25 million tokens. Longhand renders that into one readable transcript and puts the whole thing — 2.24 million tokens — in a single request to SubQ Savant, then answers questions that need the whole record.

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

`longhand.query_questions` does not invent answers and does not grade by vibes.

- **scored** questions have a gold answer computed from the transcript itself, so it cannot drift from the data: session count, busiest month, longest gap, the most repeated sentence and its count, count before a date, distinct days in a month, quietest month, sessions with no human turn, the first human turn.
- **cited** questions ask for a finding ("where did I tell the agent to stop doing something, and got curt about it?"). An answer passes only if it names a session id that exists in the transcript **and** quotes a span of at least three words that is verbatim in that session's text. A fabricated quote fails.

## Run

```bash
python3 -m longhand stats --tier voice  --out corpus/voice.txt
python3 -m longhand stats --tier record --out corpus/record.txt

# needs SUBQ_API_KEY in the environment or a gitignored .env in the repo
python3 -m longhand.bench --modes retrieval,voice,record --out runs/bench.jsonl --concurrency 3
python3 -m longhand.report runs/bench.jsonl
```

e.g. `.env`:

```
SUBQ_API_KEY=...
# optional: an OpenAI-compatible proxy/model id instead of https://api.subq.ai/v1 + subq-savant-1.4
SUBQ_BASE_URL=https://api.subq.ai/v1
SUBQ_MODEL=subq-savant-1.4
```

## Results

RESULTS_PLACEHOLDER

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
