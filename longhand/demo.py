"""Deterministic >1.1M-token synthetic multi-agent transcript generator.

Creates a realistic 8-month engineering history (~240 sessions across Hermes,
Claude Code, Codex, and OpenCode, ~4.4M chars / ~1.2M tokens) for a fictional
repository (`northstar-cloud`) with subtle, widely spaced cross-month patterns:
  - 5 recurring friction loops spread across May–December 2026
  - 3 abandoned/stalled initiatives
  - 3 preference & architecture reversals
  - 3 repeated manual chores
buried inside realistic feature work, test logs, diffs, and tool outputs.

Gives judges and readers a 100% reproducible >1M-token benchmark & live demo
with zero private history exposed.
"""
from __future__ import annotations

import argparse
import os
import random
from datetime import datetime, timedelta

SOURCES = [
    ("claude-code", "claude-sonnet-4-6", "/Users/maya/src/northstar-cloud"),
    ("codex", "gpt-5.3-codex", "/Users/maya/src/northstar-cloud"),
    ("hermes", "subq-savant-1.4", "/Users/maya/src/northstar-cloud"),
    ("opencode", "subq-savant-1.4", "/Users/maya/src/northstar-cloud"),
]

# Planted cross-month signals: (day_offset, source_idx, title, human_turn, agent_reply, tool_line)
PLANTED_EVENTS = [
    # Loop 1: Agents keep editing generated migrations / pushing destructive schema drops
    (11, 0, "Add org seats column",
     "Stop editing existing migration files in db/migrations — always create a new numbered migration instead.",
     "Reverted 0014_orgs.sql and created 0041_org_seats.sql.",
     "~ bash: git checkout -- db/migrations/0014_orgs.sql"),
    (59, 1, "Billing webhook idempotency",
     "You modified 0038_webhooks.sql in place again. Never touch a migration that already ran on staging.",
     "Understood, restored 0038_webhooks.sql and added 0049_webhook_dedupe.sql.",
     "~ shell: git diff db/migrations/0038_webhooks.sql"),
    (128, 2, "Audit log retention index",
     "Seriously, stop rewriting old SQL migrations! That broke staging deploys twice already. Always append a new file.",
     "Rolled back the edit to 0029_audit.sql and generated 0063_audit_idx.sql.",
     "~ terminal: ls db/migrations | tail -n 5"),
    (194, 3, "SSO domain verification column",
     "Again with editing an existing migration file? Revert 0052_sso.sql and make 0078_sso_verified.sql.",
     "Reverted 0052_sso.sql and created 0078_sso_verified.sql.",
     "~ bash: psql $STAGING_DB -c '\\d sso_domains'"),

    # Loop 2: Agents keep running the full 9-minute e2e Playwright suite instead of targeted unit tests
    (19, 1, "Fix invoice CSV rounding",
     "Do not run the full Playwright e2e suite for a one-line backend fix — run pytest tests/unit first.",
     "Killed the Playwright run and executed pytest tests/unit/test_invoices.py (passed in 1.4s).",
     "~ shell: pytest tests/unit/test_invoices.py -q"),
    (84, 0, "Header dropdown keyboard trap",
     "Stop kicking off npm run test:e2e on every edit, it locks my laptop for nine minutes. Use vitest on the single file.",
     "Cancelled npm run test:e2e and ran npx vitest run src/components/HeaderMenu.test.tsx.",
     "~ bash: npx vitest run src/components/HeaderMenu.test.tsx"),
    (157, 3, "Rate limiter burst window",
     "Why are you running the full e2e suite again? I only touched api/ratelimit.py — run targeted pytest only.",
     "Stopped Playwright and ran pytest tests/unit/test_ratelimit.py.",
     "~ terminal: pytest tests/unit/test_ratelimit.py -v"),
    (211, 0, "Webhook retry jitter",
     "Cancel Playwright right now. Never run test:e2e unless I explicitly ask before a release.",
     "Stopped the e2e worker and verified with pytest tests/unit/test_retries.py.",
     "~ bash: pytest tests/unit/test_retries.py"),

    # Loop 3: Agents silently adding npm / pip dependencies without asking
    (27, 0, "Format duration strings",
     "Undo adding date-fns and lodash — we do not add new packages for a 10-line helper without asking first.",
     "Removed date-fns and lodash from package.json and wrote formatDuration in src/lib/time.ts.",
     "~ bash: npm uninstall date-fns lodash"),
    (103, 2, "Retry HTTP webhook delivery",
     "Why did you pip install tenacity and httpx? Strip them out and use urllib or existing requests; ask before adding deps.",
     "Removed tenacity and httpx from pyproject.toml and implemented exponential backoff with stdlib time.",
     "~ terminal: git diff pyproject.toml"),
    (176, 1, "CSV export streaming",
     "Remove papaparse from package.json right now. Stop installing third-party dependencies without asking me first.",
     "Uninstalled papaparse and wrote a 25-line RFC 4180 CSV encoder.",
     "~ shell: npm uninstall papaparse"),

    # Loop 4: Agents mocking out failing tests instead of fixing the underlying bug
    (44, 2, "Fix flaky OAuth refresh",
     "Do not paper over a failing test by mocking out token validation! Revert the mock and fix the clock skew bug.",
     "Removed the mock in test_oauth.py and fixed the 30s leeway check in auth/tokens.py.",
     "~ terminal: pytest tests/unit/test_oauth.py"),
    (139, 0, "Stripe proration edge case",
     "You weakened the assertion in test_proration.py to make CI green. Restore the strict cent check and fix the math.",
     "Restored exact integer-cent assertions and corrected the leap-year denominator in billing/prorate.py.",
     "~ bash: pytest tests/unit/test_proration.py"),
    (205, 1, "Permission boundary check",
     "Stop skipping or relaxing security tests when they fail — put back test_cross_tenant_read and fix the SQL filter.",
     "Restored test_cross_tenant_read and added the missing org_id predicate in queries/reports.sql.",
     "~ shell: pytest tests/security/test_tenants.py"),

    # Loop 5: Force pushing / dirty commits directly on main
    (67, 1, "Hotfix healthcheck endpoint",
     "Never commit or push straight to main. Open a feature branch and PR even for a two-line hotfix.",
     "Reset local main to origin/main and pushed fix/healthcheck-timeout as PR #188.",
     "~ shell: git checkout -b fix/healthcheck-timeout"),
    (166, 2, "Update API rate limit docs",
     "You pushed straight to main again without a branch! Revert and open a pull request.",
     "Created PR #312 after restoring main.",
     "~ terminal: git checkout -b docs/rate-limits"),

    # Abandoned Thread 1: Rust WASM formula engine
    (36, 0, "Prototype Rust WASM formula engine",
     "Let us start prototyping a Rust WASM engine in crates/formula-wasm to replace our slow JS spreadsheet evaluator.",
     "Scaffolded crates/formula-wasm with Cargo.toml and a minimal tokenizer; compiles to 42KB wasm.",
     "~ bash: cargo build --target wasm32-unknown-unknown"),
    (52, 0, "Wire formula-wasm into worker",
     "Pause formula-wasm benchmarks for a couple days while we finish the Q2 billing launch, we will come back to it next week.",
     "Left crates/formula-wasm on branch feat/formula-wasm with benchmark notes in README.",
     "~ bash: git status --short"),

    # Abandoned Thread 2: SOC2 automated evidence collector
    (91, 2, "SOC2 evidence collector CLI",
     "Kick off scripts/soc2_collect.py to pull GitHub branch protection rules and AWS IAM snapshots every Friday.",
     "Implemented GitHub branch protection exporter; AWS IAM collector left as TODO pending read-only role ARN.",
     "~ terminal: python scripts/soc2_collect.py --dry-run"),
    (108, 2, "Add IAM role to soc2_collect",
     "Hold off on finishing soc2_collect.py until DevOps hands over the audit ARN; park it for now.",
     "Added TODO marker in scripts/soc2_collect.py and stopped before IAM integration.",
     "~ terminal: git commit -m 'wip: soc2 github collector'"),

    # Abandoned Thread 3: Mobile offline sync cache
    (145, 3, "IndexedDB offline queue draft",
     "Start building an IndexedDB write queue in web/src/offline/queue.ts so field reps can edit inspections on flights.",
     "Implemented enqueue/flush skeleton and unit test stub; conflict resolution still unimplemented.",
     "~ bash: npx vitest run src/offline/queue.test.ts"),

    # Drift 1: ORM (Prisma) -> raw SQL + lightweight query helpers
    (15, 0, "Model team invites in Prisma",
     "Keep every single database query inside Prisma so we get strict generated types across the whole backend.",
     "Added TeamInvite model to schema.prisma and generated client types.",
     "~ bash: npx prisma generate"),
    (151, 0, "Drop Prisma for plain SQL queries",
     "Prisma query plans are killing our reporting endpoints. Stop adding Prisma models — write plain parameterized SQL in db/queries/ from now on.",
     "Migrated reporting queries to parameterized SQL files under db/queries/ and cut p95 latency from 1.8s to 95ms.",
     "~ bash: ls db/queries/"),

    # Drift 2: Microservices split -> single deployable monolith
    (31, 1, "Split notifications microservice",
     "Extract email and Slack notifications into a separate services/notifier repo with its own queue worker.",
     "Drafted services/notifier/Dockerfile and Redis consumer stub.",
     "~ shell: ls services/notifier"),
    (171, 1, "Collapse notifier back into monolith",
     "Maintaining a separate notifier service was overkill for a 4-person team. Fold it back into the main app worker.",
     "Moved notification handlers into worker/notifications.py and retired services/notifier.",
     "~ shell: git mv services/notifier/handlers.py worker/notifications.py"),

    # Drift 3: Concise PR diffs vs verbose step-by-step commentary
    (22, 2, "Walk through cache invalidation",
     "Explain every file you touch in detail before editing so I can review the full reasoning step by step.",
     "Provided a 6-paragraph architecture walkthrough before editing cache.py.",
     "~ terminal: git diff --stat"),
    (183, 2, "Cut the essays in agent replies",
     "Stop writing five-paragraph explanations before running a fix. Just apply the diff, run the targeted test, and give me three bullets.",
     "Understood — concise diffs and 3-bullet summaries only.",
     "~ terminal: pytest tests/unit/test_cache.py -q"),

    # Blind Spot 1: Manual Friday changelog + release tag choreography repeated endlessly
    (40, 2, "Cut v1.12 release changelog",
     "Grab every merged PR since last Friday, group them into Added/Fixed, bump package.json, and draft the Slack release note.",
     "Compiled v1.12 changelog from 14 PRs and updated package.json.",
     "~ terminal: git log v1.11.0..HEAD --oneline"),
    (96, 0, "Cut v1.16 release changelog",
     "Grab every merged PR since last Friday, group them into Added/Fixed, bump package.json, and draft the Slack release note.",
     "Compiled v1.16 changelog from 19 PRs and updated package.json.",
     "~ bash: git log v1.15.0..HEAD --oneline"),
    (161, 1, "Cut v1.21 release changelog",
     "Grab every merged PR since last Friday, group them into Added/Fixed, bump package.json, and draft the Slack release note.",
     "Compiled v1.21 changelog from 11 PRs and updated package.json.",
     "~ shell: git log v1.20.0..HEAD --oneline"),
    (218, 3, "Cut v1.25 release changelog",
     "Grab every merged PR since last Friday, group them into Added/Fixed, bump package.json, and draft the Slack release note.",
     "Compiled v1.25 changelog from 16 PRs and updated package.json.",
     "~ bash: git log v1.24.0..HEAD --oneline"),

    # Blind Spot 2: Manually re-explaining local staging env / seed command every couple weeks
    (48, 0, "Reset local seed database",
     "Remember our local Postgres runs on port 5439 with user northstar_dev and you have to run scripts/seed_demo.py before API tests.",
     "Connected on port 5439 and ran scripts/seed_demo.py.",
     "~ bash: PGPORT=5439 python scripts/seed_demo.py"),
    (119, 1, "API integration test env setup",
     "Again, local Postgres is on port 5439 not 5432, user northstar_dev, and you must run scripts/seed_demo.py first.",
     "Switched to PGPORT=5439 and seeded the test database.",
     "~ shell: PGPORT=5439 pytest tests/integration/test_orgs.py"),
    (189, 3, "Seed local DB for webhook test",
     "Local Postgres is on port 5439 (northstar_dev) — run scripts/seed_demo.py before starting the dev server.",
     "Seeded Postgres on port 5439 and verified webhook delivery locally.",
     "~ bash: PGPORT=5439 python scripts/seed_demo.py"),
]

_MODULES = [
    ("api/invoices.py", "billing", "invoice pagination and PDF export"),
    ("api/webhooks.py", "webhooks", "HMAC signature header validation"),
    ("web/src/pages/UsageChart.tsx", "analytics", "stacked daily usage tooltip formatting"),
    ("worker/sync_jobs.py", "worker", "background job heartbeat timeout"),
    ("api/seats.py", "orgs", "seat count enforcement on invite acceptance"),
    ("web/src/components/FilterBar.tsx", "ui", "saved filter query-string serialization"),
    ("db/queries/revenue_mrr.sql", "reporting", "monthly recurring revenue cohort rollup"),
    ("api/exports.py", "exports", "async S3 presigned download link expiry"),
    ("web/src/pages/AuditLog.tsx", "security", "actor email search debounce"),
    ("worker/digest.py", "notifications", "weekly admin digest timezone alignment"),
    ("api/api_keys.py", "auth", "scoped read-only API token rotation"),
    ("web/src/components/TableSort.tsx", "ui", "multi-column sort indicator accessibility"),
]

_LOG_TEMPLATES = [
    "collected {n} items\n{mod}: {passed} passed in {sec:.2f}s\nCoverage: {cov}% ({lines} statements, {miss} missed)",
    "diff --git a/{mod} b/{mod}\n@@ -{l1},14 +{l1},19 @@ def handle_{area}(ctx, payload):\n-    limit = min(payload.get('limit', 50), 200)\n+    limit = max(1, min(int(payload.get('limit', 50)), 250))\n+    cursor = decode_cursor(payload.get('cursor'))",
    "HTTP/1.1 200 OK\nX-Request-Id: req_{rid}\nX-Query-Ms: {ms}\n{{\"status\":\"ok\",\"area\":\"{area}\",\"rows\":{n},\"has_more\":false}}",
    "Build succeeded in {sec:.2f}s\n  dist/assets/index-{rid}.js   184.2 kB | gzip: 58.1 kB\n  dist/assets/{area}-{rid}.js    24.6 kB | gzip:  8.4 kB",
]


def _noise_turns(rng: random.Random, mod: str, area: str, topic: str, n_turns: int) -> list[str]:
    lines: list[str] = []
    prompts = [
        f"Check {mod} for edge cases in {topic} and verify with targeted unit tests.",
        f"Clean up the error messages in {mod} so operators see the exact failing field during {topic}.",
        f"Trace why p95 latency spiked on {area} requests when filtering by date range in {mod}.",
        f"Add input validation and structured logging around {topic} inside {mod}.",
        f"Refactor the helper in {mod} to handle empty responses cleanly without throwing KeyError.",
        f"Review the diff in {mod} and confirm backwards compatibility with existing {area} clients.",
    ]
    answers = [
        f"Inspected {mod} around {topic}. Found an unchecked None path when optional parameters are omitted, added an explicit guard with clear HTTP 422 feedback, and confirmed the targeted tests pass.",
        f"Profiled the {area} handler in {mod}. Replaced the N+1 lookup inside the loop with a single batched fetch and verified response payload parity against existing fixtures.",
        f"Updated {mod} to emit structured request metadata ({area}_id, elapsed_ms, row_count) and tightened boundary checks on pagination inputs. All unit assertions pass.",
        f"Refactored {mod} into two small pure helpers so {topic} can be tested deterministically without spinning up the full HTTP stack. Added three regression test cases.",
    ]
    for _ in range(n_turns):
        h = rng.choice(prompts)
        a = rng.choice(answers)
        t_log = rng.choice(_LOG_TEMPLATES).format(
            n=rng.randint(12, 94),
            mod=mod,
            area=area,
            passed=rng.randint(12, 94),
            sec=rng.uniform(0.4, 3.8),
            cov=rng.randint(84, 98),
            lines=rng.randint(180, 920),
            miss=rng.randint(4, 32),
            l1=rng.randint(25, 310),
            rid=f"{rng.randint(0x100000, 0xFFFFFF):06x}",
            ms=rng.randint(14, 185),
        )
        lines.append(f"H: {h}\n")
        lines.append(f"A: {a}\n~ terminal: pytest tests/unit/test_{area}.py -q\n")
        lines.append(f"→ {t_log}\n")
        # Add realistic multi-turn debugging exchange
        lines.append(
            f"A: Verified edge cases on `{mod}` ({topic}): empty input, boundary size={rng.randint(100, 500)}, "
            f"and duplicate request key. Leaving unrelated files untouched.\n"
            f"~ read_file: {mod}\n"
            f"~ edit_file: {mod}\n"
        )
        lines.append(
            f"→ [{area}] check ok · rows={rng.randint(10, 400)} · checksum={rng.randint(100000, 999999)} "
            f"· elapsed={rng.randint(18, 140)}ms · warnings=0 · schema=v{rng.randint(40, 78)}\n"
        )
    return lines


def generate_demo_corpus(seed: int = 42, target_sessions: int = 360, turns_per_session: int = 14) -> str:
    """Generate a deterministic ~1.2M-token multi-agent transcript."""
    rng = random.Random(seed)
    start = datetime(2026, 5, 1, 9, 15)
    planted_by_day = {}
    for ev in PLANTED_EVENTS:
        planted_by_day.setdefault(ev[0], []).append(ev)

    parts: list[str] = []
    # Spread sessions across 230 days (May 1 – Dec 17, 2026)
    day_offsets = sorted(
        list(planted_by_day.keys())
        + [rng.randint(0, 229) for _ in range(max(0, target_sessions - len(PLANTED_EVENTS)))]
    )

    used_planted: set[int] = set()
    for idx, day_off in enumerate(day_offsets, 1):
        when = start + timedelta(days=day_off, hours=rng.randint(0, 11), minutes=rng.randint(0, 59))
        date_str = when.strftime("%Y-%m-%d %H:%M")
        sid_stamp = when.strftime("%Y%m%d_%H%M%S")
        sid_hash = f"{rng.randint(0x10000000, 0xFFFFFFFF):08x}"

        planted_ev = None
        if day_off in planted_by_day:
            for j, ev in enumerate(planted_by_day[day_off]):
                key = day_off * 100 + j
                if key not in used_planted:
                    used_planted.add(key)
                    planted_ev = ev
                    break

        mod, area, topic = rng.choice(_MODULES)
        if planted_ev:
            _, src_idx, title, h_turn, a_turn, tool_line = planted_ev
            src, model, cwd = SOURCES[src_idx]
            sid = f"{sid_stamp}_{sid_hash}"
            body = _noise_turns(rng, mod, area, topic, max(3, turns_per_session // 2))
            insert_at = len(body) // 2
            signal_block = f"H: {h_turn}\n\nA: {a_turn}\n{tool_line}\n"
            body.insert(insert_at, signal_block)
            body.extend(_noise_turns(rng, mod, area, topic, max(3, turns_per_session // 2)))
        else:
            src, model, cwd = rng.choice(SOURCES)
            title = f"{area}: {topic}"
            sid = f"{sid_stamp}_{sid_hash}"
            body = _noise_turns(rng, mod, area, topic, turns_per_session)

        header = f"# Session {date_str} · {title} · {sid}\n[{src} · {model} · {cwd}]\n"
        parts.append(header + "\n".join(body).rstrip() + "\n")

    return "\n".join(parts)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="longhand demo",
        description="Generate a reproducible >1.1M-token synthetic multi-agent transcript.",
    )
    ap.add_argument("--out", default=os.path.join("corpus", "demo.txt"))
    ap.add_argument("--sessions", type=int, default=360)
    ap.add_argument("--turns", type=int, default=14)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args(argv)

    text = generate_demo_corpus(seed=a.seed, target_sessions=a.sessions, turns_per_session=a.turns)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"wrote {a.out} ({len(text):,} chars, ~{int(len(text)/3.7):,} est tokens, {a.sessions} sessions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
