# longhand

**Mine your whole AI agent history in one SubQ Savant request — verify every quote verbatim, and compile an `AGENTS.md` patch.**

[![Interactive Demo Report](docs/preview-hero.png)](docs/index.html)

Point `longhand` at months of local sessions across **Hermes, Claude Code, Codex CLI, OpenCode, or Markdown journals**. It strips harness boilerplate, merges every agent into one chronological transcript (1M–3M+ tokens), sends the entire record to **SubQ Savant (`subq-savant-1.4`) in a single request**, and outputs:

1. **Recurring friction loops** — mistakes and corrections repeated across months and agents.
2. **Abandoned threads** — initiatives started and quietly parked before resolution.
3. **Contradictions & drift** — architecture and preference reversals over time.
4. **Workflow blind spots** — manual chores retyped over and over.
5. **A compiled `AGENTS.md` patch** — ready-to-paste rules where every rule cites the session IDs that proved you need it.
6. **A self-contained interactive HTML dossier** (`autopsy.html`) with a side-by-side **BM25 retrieval ablation**.

Every single quote is **machine-verified verbatim against the raw transcript on disk** (`verified`, `wrong_session`, `unknown_session`, or `unverified`). No vibes, no unverified summaries, zero external dependencies (Python standard library only).

---

## Why not retrieval?

Top-k RAG can find one session when you already know what keywords to search. It cannot look across eight months of four different coding agents and tell you what you kept correcting, what architecture stance quietly flipped, what you silently abandoned, or what setup instructions you retyped five times.

To prove it without a strawman, `longhand autopsy` runs the **exact same prompt, same model (`subq-savant-1.4`), same 32K output cap, and same verbatim citation verifier** on both the full transcript and BM25 top-16 passages from 5 diagnostic queries.

### Reproducible 1.2M-token multi-agent benchmark (`northstar-cloud`)

Anyone can reproduce this run in two commands using the deterministic synthetic 8-month corpus (`360` sessions across OpenCode, Hermes, Claude Code, and Codex; `4.51M` chars; `1,201,703` actual Savant prompt tokens) — inspect the live generated dossier at [`docs/index.html`](docs/index.html) and compiled rules at [`docs/demo_run/AGENTS.patch.md`](docs/demo_run/AGENTS.patch.md).

| mode | prompt tokens | wall time | verbatim quotes verified | sessions cited | multi-session friction loops | drifts found | abandoned threads |
|---|---|---|---|---|---|---|---|
| **BM25 top-16 (5 queries)** | 10,161 | 141.5s | 17 / 17 (100%) | 13 | 2 / 5 | 1 / 3 | 3 / 3 |
| **Full history (1 Savant call)** | **1,201,703** | **157.1s** | **34 / 34 (100%)** | **32** | **5 / 5** | **3 / 3** | **3 / 3** |

What BM25 missed even with five targeted queries and the same 32K output cap:
- Missed 3 of 5 recurring friction loops: full Playwright runs on tiny backend fixes (4 sessions), weakened/mocked failing tests (3 sessions), and repeated direct pushes to `main` (saw only 1 session, so it couldn't tell it recurred).
- Missed 2 of 3 architecture/style reversals (notifier microservice extracted then collapsed; verbose explanations requested then banned).
- Missed the repeated local Postgres port `5439` + `seed_demo.py` re-education loop across 3 different agents.
- **Latency surprise:** reading **118x more context** (`1.20M` vs `10.2K` tokens) took only **15.6 seconds longer** (`157.1s` vs `141.5s`), and all **31 / 31** session IDs in the compiled `AGENTS.md` patch verified cleanly.

### Real workstation run — 851 sessions across 4 coding agents (`0.91M` voice / `2.83M` record)

Running `python -m longhand autopsy --source all` on my own machine merged **851 work sessions** from May–December 2026 (`818` Hermes, `72` OpenCode, `9` Claude Code, `3` Codex — `98.8M` raw chars on disk; raw outputs gitignored in `runs/`):

| mode | prompt tokens | wall time | verbatim quotes verified | sessions cited | multi-session loops | timeline span | `AGENTS.md` rule citations |
|---|---|---|---|---|---|---|---|
| **BM25 top-16 (5 queries)** | 10,971 | 173.9s | 22 / 22 (100%) | 8 | **1** | 166 days | 11 / 11 |
| **Full `voice` (1 Savant call)** | **913,496** | **433.5s** | **44 / 46 (95.7%, 0 fabricated)** | **40** | **6** | **203 days** | **32 / 32** |
| **Full `record` (1 Savant call)** | **2,831,384** | 510.1s | 10 / 13 in loops (0 fabricated)* | 8+ | 3+ | 201 days | truncated* |

What the real workstation runs proved — without dressing it up:

- **6x more multi-session loops, 5x more sessions:** on messy real logs, BM25 top-16 saw only `8` sessions and could prove only **1** recurring multi-session loop. One Savant call over the full `voice` tier cited **`40` distinct sessions across `203` days**, proved **6 multi-session friction loops**, **5 abandoned threads**, **4 contradictions/drifts**, and compiled **32/32 valid `AGENTS.md` rule citations** with **0 fabricated quotes** (the 2 non-exact hits were real verbatim quotes attributed to a neighbouring session and caught as `wrong_session`).
- **SSE streaming mattered at 2.83M tokens:** non-streaming `chat/completions` dropped at `5m48s` (`RemoteDisconnected`). Switching `longhand/savant.py` to SSE streaming (`stream=True`, `stream_options.include_usage=True`) kept the `2,831,384`-token `record` call alive through completion (`2,831,360` cached prompt tokens on retry).
- **\*Why `voice` beat `record` again:** at default reasoning effort and `max_tokens=32000`, the 2.83M `record` call spent all `32,000` tokens on reasoning and returned empty text. Raising the cap to `64,000` with `reasoning_effort="medium"` surfaced the same core loops (`0` fabricated quotes), but mid-JSON Savant mimicked a `... [truncated 7888 chars] ...` marker from truncated tool outputs in the `record` corpus. Dropping tool-output dumps (`voice` tier) avoided both the truncation mimicry and the reasoning-budget blowup.

---

## Quickstart (zero `pip install`)

Requires Python 3.10+ and a `SUBQ_API_KEY` in the environment or a gitignored `.env` file.

```bash
# 1. Run an autopsy across every coding agent found on your machine
#    (auto-discovers Hermes, Claude Code, Codex CLI, and OpenCode)
python3 -m longhand autopsy --source all --tier voice --out-dir runs/autopsy

# Or target one specific agent or a folder of Markdown journals:
python3 -m longhand autopsy --source claude   --out-dir runs/claude_autopsy
python3 -m longhand autopsy --source codex    --out-dir runs/codex_autopsy
python3 -m longhand autopsy --source opencode --out-dir runs/opencode_autopsy
python3 -m longhand autopsy --source markdown --path ./journals --out-dir runs/journal_autopsy

# 2. Or reproduce the 1.2M-token public demo without using personal logs
python3 -m longhand demo --out corpus/demo.txt
python3 -m longhand autopsy --corpus corpus/demo.txt --out-dir runs/demo_autopsy
```

Outputs written to `--out-dir`:
- `autopsy.html` — self-contained interactive dossier (timeline density strip, verbatim quote receipts with expandable context, Full-Context vs BM25 toggle, one-click `AGENTS.md` copy/download)
- `AGENTS.patch.md` — drop-in ruleset compiled from verified friction loops
- `autopsy.json` — full structured findings, usage telemetry, and per-quote verification statuses

`.env` example:

```env
SUBQ_API_KEY=...
# optional overrides:
SUBQ_BASE_URL=https://api.subq.ai/v1
SUBQ_MODEL=subq-savant-1.4
```

Other commands:

```bash
# Inspect corpus stats & export raw transcript
python3 -m longhand stats --source all --tier record --out corpus/record.txt

# Ask one ad-hoc question across the whole record
python3 -m longhand ask "What did I keep asking for and never get?"

# Re-render HTML + AGENTS.patch.md from an existing autopsy.json
python3 -m longhand render runs/autopsy/autopsy.json

# Run the original 11-question retrieval vs voice vs record ablation
python3 -m longhand bench --modes retrieval,voice,record --out runs/bench.jsonl --concurrency 3
python3 -m longhand report runs/bench.jsonl
```

---

## How the transcript is built

Agent stores are machine inboxes, not clean chat logs. On my Hermes `state.db` (`46,837` active rows, `94.8M` chars):

- `9,658` `user` rows were written by harnesses, not by me: FireRed game-loop prompts, cron headers, retry nags, validator rejections, Cloudroom system wrappers, Buzz event wrappers, and connection checks.
- `15,007` rows are tool outputs (`50.3M` chars of terminal text).

`longhand.scaffold.operator_text` strips harness wrappers and drops machine rows deterministically (keeping `783` real human turns out of `46,837` rows — `1.7%`). `longhand.adapters` normalizes Hermes, Claude Code (`~/.claude/projects/**/*.jsonl`), Codex CLI (`~/.codex/sessions/**/*.jsonl`), OpenCode (`~/.local/share/opencode/opencode.db`), and Markdown folders into the same transcript format in two tiers:

| tier | what it keeps | Hermes chars | est. tokens |
|---|---|---|---|
| `voice` | human turns, agent answers, one diary line per tool call (`~ terminal: <cmd>`) | 2,777,972 | 0.75M |
| `record` | `voice` + first 400 chars of every tool output + longer turn caps (6,000 / 3,000) | 8,269,689 | 2.24M |

---

## Original 11-question ablation (counting & absence vs BM25)

Before adding Pattern Autopsy, `longhand` tested 11 deterministic scored/cited questions across `retrieval`, `voice` (`826K` tokens), and `record` (`2.57M` tokens) on the same Hermes store (`subq-savant-1.4`, Dec 16–18, 2026; raw rows gitignored in `runs/bench_final.jsonl`):

| mode | what the model sees | prompt tokens / question | passed | median s |
|---|---|---|---|---|
| retrieval | BM25 top-8 passages | 5,521 (mean) | 2 / 11 | 27.7 |
| voice | whole `voice` tier in one request | 826,818 (mean) | 6 / 11 | 67.6 |
| record | whole `record` tier in one request | 2,566,484 (mean) | 4 / 11 | 109.5 |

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

That earlier benchmark taught the exact design lesson behind Longhand's Autopsy mode: exact counting across 2.5M tokens is still hard for LLMs, whereas **cross-month synthesis with verbatim-verified citations** is where a multi-million-token window crushes retrieval.

---

## Limits, honestly

- **Privacy:** `corpus/`, `runs/`, `answers/`, and `.env` are gitignored so personal transcripts and runs never leave your machine. Only the synthetic `northstar-cloud` demo lives in `docs/`.
- **Verbatim checking is strict on purpose:** a paraphrased or lightly edited quote fails verification (`unverified`), and a real quote paired with the wrong session ID is flagged as `wrong_session` with its true session surfaced.
- **`record` tier noise:** including 400-char truncated tool outputs pushes past 2.8M tokens, increases reasoning budget consumption, and can occasionally introduce truncation artifacts; `voice` tier is faster and cleaner for most histories.
- **Scaffold filters are explicit, not magical:** `scaffold.py` strips observed Hermes/Cloudroom/Buzz/Claude/Codex harness wrappers rather than guessing with another LLM.

## Built with

Python standard library only (`urllib`, `sqlite3`, `json`, `re`, `html`). SubQ Savant (`subq-savant-1.4`) via the OpenAI-compatible streaming Chat Completions endpoint. No frameworks.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Licence

MIT
