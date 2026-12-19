# AGENTS.md (Compiled by Longhand Agent Autopsy)

> Ruleset compiled from the operator's full multi-month agent history, covering the corrections that recurred and the architecture stances that changed.

<!-- Generated from 360 sessions (2026-05-01 to 2026-12-16), 34/34 verbatim-verified receipts -->

## Database & Migrations

- **Never edit an existing migration file; revert the change and add a new numbered migration.** — In-place edits broke staging deploys twice. _(evidence: `20260512_122400_c61df906`, `20260629_153700_9af0cf0c`, `20260906_173800_564a867c`, `20261111_173500_adf97618`)_
- **Write data and reporting queries as parameterized SQL under db/queries/; do not add new Prisma models.** — Prisma query plans were killing reporting latency. _(evidence: `20260929_104100_a7bc622b`)_
- **Assume local Postgres is port 5439 with user northstar_dev and run scripts/seed_demo.py before API tests or the dev server.** — This was retyped in three separate sessions. _(evidence: `20260618_104600_ab428238`, `20260828_101600_aeb3f899`, `20261106_142400_24b34d37`)_

## Testing

- **Run the narrowest targeted test first; never start Playwright or npm run test:e2e unless explicitly asked.** — Full e2e runs locked the machine for minutes on one-line fixes. _(evidence: `20260520_194300_cc3e34af`, `20260724_132100_5f15fdac`, `20261005_185900_e7ee4a66`, `20261128_173800_d9e37188`)_
- **Never weaken, skip, or mock away a failing assertion; restore the strict test and fix the root cause.** — Green CI was being bought instead of fixing bugs. _(evidence: `20260614_190800_c2ed003d`, `20260917_165300_f7daa4a6`, `20261122_104200_21f1abc3`)_
- **Keep cent-level and security assertions exact when touching billing or tenant code.** — Relaxed checks hid proration and cross-tenant bugs. _(evidence: `20260917_165300_f7daa4a6`, `20261122_104200_21f1abc3`)_

## Dependencies

- **Ask before adding any third-party dependency; prefer stdlib or already-installed packages.** — Packages were added for 10-line helpers and then removed. _(evidence: `20260528_203800_a04ada37`, `20260812_152000_3758c48e`, `20261024_103600_8558c438`)_
- **When a dependency is rejected, remove it from the manifest and reimplement with existing code in the same session.** — Leftover packages kept reappearing in package.json and pyproject.toml. _(evidence: `20260528_203800_a04ada37`, `20260812_152000_3758c48e`, `20261024_103600_8558c438`)_

## Git & Delivery

- **Never commit or push to main; open a feature branch and PR even for two-line hotfixes.** — Direct-to-main pushes had to be reverted twice. _(evidence: `20260707_193300_7eec28ad`, `20261014_144000_93dfa6c4`)_
- **After applying a diff and running the targeted test, summarize in three bullets rather than paragraphs.** — Long explanations were explicitly banned. _(evidence: `20261031_102800_1cb532db`)_
- **Keep notifications in the monolith worker; do not extract services without an explicit request.** — The notifier split was reversed as overkill. _(evidence: `20261019_152600_353ebdb7`)_

## Thread Hygiene

- **When pausing a project, leave the branch name, a TODO, and a resume note, and surface it in the next session.** — Formula-wasm, soc2_collect, and the offline queue all stalled silently. _(evidence: `20260622_141600_9c9bcaa6`, `20260817_140900_817f8b70`, `20260923_150900_15246b4c`)_
- **Report parked work explicitly instead of dropping it from the conversation.** — The operator had to re-ask where threads stood. _(evidence: `20260817_140900_817f8b70`)_
