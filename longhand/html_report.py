"""Self-contained interactive HTML forensic dossier renderer for Longhand Agent Autopsy.

Zero external runtime dependencies: generates one standalone HTML file with
embedded JSON data, interactive month-span timeline highlighting, verbatim
quote receipt inspector, Full-Context vs BM25 Retrieval switcher, and
one-click AGENTS.md patch copy/download.
"""
from __future__ import annotations

import html
import json

from .autopsy import render_agents_patch_md


def _esc(s: object) -> str:
    return html.escape(str(s or ""), quote=True)


def render_html(payload: dict, title: str | None = None) -> str:
    meta = payload.get("meta") or {}
    full = payload.get("full") or {}
    ret = payload.get("retrieval")
    patch_md = render_agents_patch_md(payload)
    patch_md_ret = (
        render_agents_patch_md({"meta": meta, "full": ret, "agents_md_patch": ret.get("agents_md_patch") or {}})
        if ret
        else ""
    )

    page_title = title or f"Longhand Autopsy — {meta.get('sessions', 0)} sessions"
    data_blob = json.dumps(
        {
            "meta": meta,
            "full": full,
            "retrieval": ret,
            "patch_md": patch_md,
            "patch_md_ret": patch_md_ret,
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{_esc(page_title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&family=Newsreader:ital,opsz,wght@0,6..72,400..600;1,6..72,400&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />
<style>
  :root {{
    --ground: #F4F6F9;
    --sheet: #FFFFFF;
    --sheet-subtle: #F8FAFC;
    --ink: #141D2F;
    --ink-muted: #52607A;
    --line: #DDE3EE;
    --line-strong: #C3CDE0;
    --cobalt: #1E4ED8;
    --cobalt-soft: #EEF3FF;
    --emerald: #0E7C5B;
    --emerald-soft: #EAF8F2;
    --amber: #B45309;
    --amber-soft: #FEF6E7;
    --crimson: #B42318;
    --crimson-soft: #FEF1F0;
    --font-serif: 'Newsreader', Georgia, 'Times New Roman', serif;
    --font-sans: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    --font-mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }}

  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    margin: 0;
    background: var(--ground);
    color: var(--ink);
    font-family: var(--font-sans);
    font-size: 15px;
    line-height: 1.62;
    -webkit-font-smoothing: antialiased;
  }}

  a {{ color: var(--cobalt); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}

  .shell {{
    max-width: 1280px;
    margin: 0 auto;
    padding: 28px 24px 80px;
    display: grid;
    grid-template-columns: 272px minmax(0, 1fr);
    gap: 32px;
    align-items: start;
  }}

  /* Sticky Left Rail */
  .rail {{
    position: sticky;
    top: 24px;
    display: flex;
    flex-direction: column;
    gap: 18px;
  }}

  .brand {{
    background: var(--sheet);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 18px 18px 16px;
  }}
  .brand-wordmark {{
    font-family: var(--font-serif);
    font-size: 22px;
    font-weight: 600;
    letter-spacing: -0.02em;
    color: var(--ink);
    display: flex;
    align-items: baseline;
    justify-content: space-between;
  }}
  .brand-tag {{
    font-family: var(--font-sans);
    font-size: 12px;
    font-weight: 500;
    color: var(--cobalt);
    background: var(--cobalt-soft);
    padding: 2px 8px;
    border-radius: 999px;
  }}
  .brand-sub {{
    margin: 6px 0 0;
    font-size: 13px;
    color: var(--ink-muted);
    line-height: 1.45;
  }}

  .ledger {{
    background: var(--sheet);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 16px 18px;
  }}
  .ledger-title {{
    font-size: 13px;
    font-weight: 600;
    color: var(--ink);
    margin: 0 0 12px;
  }}
  .ledger-row {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    padding: 6px 0;
    border-top: 1px solid var(--line);
    font-size: 13px;
  }}
  .ledger-row:first-of-type {{ border-top: none; padding-top: 0; }}
  .ledger-k {{ color: var(--ink-muted); }}
  .ledger-v {{ font-weight: 600; color: var(--ink); font-variant-numeric: tabular-nums; }}
  .ledger-v.good {{ color: var(--emerald); }}
  .ledger-v.warn {{ color: var(--amber); }}
  .ledger-v.bad {{ color: var(--crimson); }}

  .nav-list {{
    background: var(--sheet);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 10px;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }}
  .nav-link {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 7px 10px;
    border-radius: 4px;
    color: var(--ink);
    font-size: 13.5px;
    font-weight: 500;
  }}
  .nav-link:hover {{
    background: var(--ground);
    text-decoration: none;
  }}
  .nav-count {{
    font-size: 12px;
    color: var(--ink-muted);
    font-variant-numeric: tabular-nums;
  }}

  /* Main Sheet */
  .main {{
    display: flex;
    flex-direction: column;
    gap: 24px;
    min-width: 0;
  }}

  .sheet {{
    background: var(--sheet);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 28px 32px;
  }}

  .masthead {{
    padding: 32px 32px 26px;
  }}
  .masthead-meta {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px 18px;
    font-size: 13px;
    color: var(--ink-muted);
    margin-bottom: 14px;
  }}
  .masthead-meta strong {{
    color: var(--ink);
    font-weight: 600;
  }}

  h1.headline {{
    font-family: var(--font-serif);
    font-size: clamp(24px, 2.4vw, 31px);
    font-weight: 500;
    line-height: 1.24;
    letter-spacing: -0.015em;
    color: var(--ink);
    margin: 0 0 12px;
    max-width: 44ch;
  }}

  .summary-prose {{
    margin: 0;
    font-size: 15.5px;
    line-height: 1.66;
    color: #2A354B;
    max-width: 72ch;
  }}

  /* Timeline Strip — the visual centerpiece */
  .timeline-box {{
    margin-top: 24px;
    padding-top: 18px;
    border-top: 1px solid var(--line);
  }}
  .timeline-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    margin-bottom: 10px;
    flex-wrap: wrap;
  }}
  .timeline-caption {{
    font-size: 13px;
    font-weight: 600;
    color: var(--ink);
  }}
  .timeline-hint {{
    font-size: 12.5px;
    color: var(--ink-muted);
  }}
  .timeline-bars {{
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: 1fr;
    gap: 8px;
    align-items: end;
    height: 74px;
    padding-bottom: 4px;
  }}
  .t-col {{
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 6px;
    height: 100%;
    justify-content: flex-end;
    cursor: default;
  }}
  .t-bar-wrap {{
    width: 100%;
    flex: 1;
    display: flex;
    align-items: flex-end;
  }}
  .t-bar {{
    width: 100%;
    background: #DCE4F2;
    border-radius: 3px 3px 0 0;
    min-height: 6px;
    transition: background-color 140ms ease, transform 140ms ease;
    position: relative;
  }}
  .t-col.cited .t-bar {{
    background: #98B2F0;
  }}
  .t-col.active .t-bar {{
    background: var(--cobalt);
    transform: scaleY(1.04);
    transform-origin: bottom;
  }}
  .t-label {{
    font-size: 11.5px;
    color: var(--ink-muted);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}
  .t-col.active .t-label {{
    color: var(--cobalt);
    font-weight: 700;
  }}

  /* Mode Switcher & Ablation Bar */
  .controls {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
    margin-top: 22px;
    padding-top: 18px;
    border-top: 1px solid var(--line);
  }}
  .segmented {{
    display: inline-flex;
    background: var(--ground);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 3px;
    gap: 2px;
  }}
  .seg-btn {{
    border: none;
    background: transparent;
    color: var(--ink-muted);
    font-family: var(--font-sans);
    font-size: 13px;
    font-weight: 600;
    padding: 6px 12px;
    border-radius: 4px;
    cursor: pointer;
  }}
  .seg-btn.active {{
    background: var(--sheet);
    color: var(--ink);
    box-shadow: 0 1px 2px rgba(20, 29, 47, 0.08);
  }}
  .seg-btn:focus-visible, .btn:focus-visible, .receipt-toggle:focus-visible {{
    outline: 2px solid var(--cobalt);
    outline-offset: 2px;
  }}

  .filter-group {{
    display: flex;
    gap: 8px;
    align-items: center;
    flex-wrap: wrap;
  }}
  .chip {{
    border: 1px solid var(--line);
    background: var(--sheet);
    color: var(--ink-muted);
    font-family: var(--font-sans);
    font-size: 12.5px;
    font-weight: 500;
    padding: 5px 10px;
    border-radius: 999px;
    cursor: pointer;
  }}
  .chip.active {{
    border-color: var(--cobalt);
    background: var(--cobalt-soft);
    color: var(--cobalt);
    font-weight: 600;
  }}

  /* Ablation Comparison Panel */
  .ablation-grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
  }}
  .ablation-col {{
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 18px 20px;
    background: var(--sheet-subtle);
  }}
  .ablation-col.winner {{
    background: var(--sheet);
    border-color: var(--cobalt);
  }}
  .ablation-name {{
    font-size: 14px;
    font-weight: 700;
    color: var(--ink);
    margin: 0 0 4px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .ablation-sub {{
    font-size: 12.5px;
    color: var(--ink-muted);
    margin: 0 0 14px;
  }}
  .ablation-metrics {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px 14px;
  }}
  .metric-cell {{
    border-top: 1px solid var(--line);
    padding-top: 8px;
  }}
  .metric-val {{
    font-size: 19px;
    font-weight: 700;
    color: var(--ink);
    font-variant-numeric: tabular-nums;
    line-height: 1.2;
  }}
  .metric-lbl {{
    font-size: 12px;
    color: var(--ink-muted);
    margin-top: 2px;
  }}

  /* Section Headings */
  .sec-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    margin-bottom: 18px;
    flex-wrap: wrap;
  }}
  h2.sec-title {{
    font-family: var(--font-serif);
    font-size: 24px;
    font-weight: 500;
    letter-spacing: -0.01em;
    margin: 0;
    color: var(--ink);
  }}
  .sec-note {{
    font-size: 13px;
    color: var(--ink-muted);
  }}

  /* Finding Entries (Forensic Ledger style, not SaaS cards) */
  .finding {{
    border-top: 1px solid var(--line);
    padding: 20px 0 22px 16px;
    border-left: 3px solid transparent;
    transition: border-left-color 140ms ease, background-color 140ms ease;
  }}
  .finding:first-of-type {{ border-top: 1px solid var(--line-strong); }}
  .finding.sev-high {{ border-left-color: var(--crimson); }}
  .finding.sev-medium {{ border-left-color: var(--cobalt); }}
  .finding.sev-low {{ border-left-color: var(--line-strong); }}
  .finding:hover {{ background: #FAFBFD; }}

  .finding-top {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    flex-wrap: wrap;
  }}
  .finding-title {{
    font-size: 16.5px;
    font-weight: 700;
    color: var(--ink);
    margin: 0;
  }}
  .finding-badges {{
    display: flex;
    gap: 8px;
    align-items: center;
    flex-wrap: wrap;
  }}
  .pill {{
    font-size: 12px;
    font-weight: 600;
    padding: 2px 9px;
    border-radius: 999px;
    white-space: nowrap;
  }}
  .pill-high {{ background: var(--crimson-soft); color: var(--crimson); }}
  .pill-medium {{ background: var(--cobalt-soft); color: var(--cobalt); }}
  .pill-low {{ background: var(--ground); color: var(--ink-muted); }}
  .pill-ok {{ background: var(--emerald-soft); color: var(--emerald); }}
  .pill-warn {{ background: var(--amber-soft); color: var(--amber); }}
  .pill-bad {{ background: var(--crimson-soft); color: var(--crimson); }}

  .finding-body {{
    margin: 8px 0 12px;
    color: #2A354B;
    max-width: 72ch;
  }}

  .drift-pair {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
    margin: 10px 0 14px;
  }}
  .drift-box {{
    background: var(--sheet-subtle);
    border: 1px solid var(--line);
    border-radius: 4px;
    padding: 10px 12px;
    font-size: 13.5px;
  }}
  .drift-label {{
    font-size: 12px;
    font-weight: 600;
    color: var(--ink-muted);
    margin-bottom: 4px;
  }}

  .rule-callout {{
    margin: 12px 0 14px;
    padding: 10px 14px;
    background: var(--cobalt-soft);
    border-left: 3px solid var(--cobalt);
    border-radius: 0 4px 4px 0;
    font-size: 13.5px;
    color: var(--ink);
    max-width: 74ch;
  }}
  .rule-callout strong {{ color: var(--cobalt); }}

  /* Verbatim Evidence Receipts */
  .evidence-list {{
    display: flex;
    flex-direction: column;
    gap: 8px;
  }}
  .receipt {{
    border: 1px solid var(--line);
    border-radius: 5px;
    padding: 10px 12px;
    background: var(--sheet);
  }}
  .receipt.st-verified {{ border-left: 3px solid var(--emerald); }}
  .receipt.st-wrong_session {{ border-left: 3px solid var(--amber); }}
  .receipt.st-unverified, .receipt.st-unknown_session {{ border-left: 3px solid var(--crimson); }}

  .receipt-quote {{
    font-family: var(--font-serif);
    font-size: 15px;
    color: var(--ink);
    margin: 0 0 6px;
    line-height: 1.5;
  }}
  .receipt-foot {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    font-size: 12px;
    color: var(--ink-muted);
  }}
  .receipt-meta {{
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }}
  .sid {{
    font-family: var(--font-mono);
    font-size: 11.5px;
    color: var(--ink);
    background: var(--ground);
    padding: 2px 6px;
    border-radius: 3px;
  }}
  .receipt-toggle {{
    border: none;
    background: transparent;
    color: var(--cobalt);
    font-family: var(--font-sans);
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    padding: 2px 4px;
  }}
  .receipt-snippet {{
    display: none;
    margin-top: 10px;
    padding: 10px 12px;
    background: #F6F8FB;
    border: 1px solid var(--line);
    border-radius: 4px;
    font-family: var(--font-mono);
    font-size: 12px;
    line-height: 1.55;
    color: #243047;
    white-space: pre-wrap;
    word-break: break-word;
  }}
  .receipt.open .receipt-snippet {{ display: block; }}

  /* Compiled AGENTS.md Patch */
  .patch-actions {{
    display: flex;
    gap: 8px;
    align-items: center;
  }}
  .btn {{
    border: 1px solid var(--line-strong);
    background: var(--sheet);
    color: var(--ink);
    font-family: var(--font-sans);
    font-size: 13px;
    font-weight: 600;
    padding: 7px 13px;
    border-radius: 5px;
    cursor: pointer;
  }}
  .btn:hover {{ background: var(--ground); }}
  .btn-primary {{
    background: var(--cobalt);
    border-color: var(--cobalt);
    color: #FFFFFF;
  }}
  .btn-primary:hover {{ background: #1941B5; }}

  .patch-pre {{
    margin: 0;
    padding: 18px 20px;
    background: #141D2F;
    color: #E7EDF8;
    border-radius: 6px;
    font-family: var(--font-mono);
    font-size: 12.5px;
    line-height: 1.6;
    overflow-x: auto;
    white-space: pre-wrap;
    word-break: break-word;
  }}

  .empty-note {{
    padding: 16px 0;
    color: var(--ink-muted);
    font-size: 14px;
  }}

  footer.colophon {{
    margin-top: 8px;
    font-size: 12.5px;
    color: var(--ink-muted);
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }}

  @media (max-width: 960px) {{
    .shell {{ grid-template-columns: 1fr; padding: 16px 14px 60px; }}
    .rail {{ position: static; }}
    .sheet, .masthead {{ padding: 20px 18px; }}
    .ablation-grid, .drift-pair {{ grid-template-columns: 1fr; }}
  }}

  @media (prefers-reduced-motion: reduce) {{
    * {{ transition: none !important; scroll-behavior: auto !important; }}
  }}
</style>
</head>
<body>
<div class="shell">
  <aside class="rail">
    <div class="brand">
      <div class="brand-wordmark">
        <span>Longhand</span>
        <span class="brand-tag">Agent Autopsy</span>
      </div>
      <p class="brand-sub">Whole-history pattern miner on SubQ Savant with zero-trust verbatim citation verification.</p>
    </div>

    <div class="ledger" id="rail-ledger"></div>

    <nav class="nav-list" aria-label="Report sections" id="rail-nav"></nav>
  </aside>

  <main class="main" id="main-content"></main>
</div>

<script id="autopsy-data" type="application/json">{data_blob}</script>
<script>
(function() {{
  const DATA = JSON.parse(document.getElementById('autopsy-data').textContent);
  const state = {{
    mode: 'full',          // 'full' | 'retrieval'
    verifiedOnly: false,
    highOnly: false,
    activeMonths: new Set(),
  }};

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
  const fmtInt = (n) => Number(n || 0).toLocaleString('en-US');

  function activeReport() {{
    return (state.mode === 'retrieval' && DATA.retrieval) ? DATA.retrieval : DATA.full;
  }}

  function activePatch() {{
    return (state.mode === 'retrieval' && DATA.patch_md_ret) ? DATA.patch_md_ret : DATA.patch_md;
  }}

  function citedMonthsOf(rep) {{
    const m = new Set();
    for (const sec of ['friction_loops', 'abandoned_threads', 'contradictions_and_drift', 'blind_spots']) {{
      for (const item of (rep[sec] || [])) {{
        for (const ev of (item.evidence || [])) {{
          if (ev.status === 'verified') {{
            const d = ev.session_date || ev.date || '';
            if (d.length >= 7) m.add(d.slice(0, 7));
          }}
        }}
      }}
    }}
    return m;
  }}

  function itemMonths(item) {{
    const m = new Set();
    for (const ev of (item.evidence || [])) {{
      const d = ev.session_date || ev.actual_session_date || ev.date || '';
      if (d.length >= 7) m.add(d.slice(0, 7));
    }}
    return m;
  }}

  function statusBadge(st) {{
    if (st === 'verified') return '<span class="pill pill-ok">Verified verbatim</span>';
    if (st === 'wrong_session') return '<span class="pill pill-warn">Wrong session cited</span>';
    if (st === 'unknown_session') return '<span class="pill pill-bad">Unknown session</span>';
    return '<span class="pill pill-bad">Unverified quote</span>';
  }}

  function renderEvidence(evs) {{
    if (!evs || !evs.length) return '<div class="empty-note">No receipts cited.</div>';
    return '<div class="evidence-list">' + evs.map((ev, idx) => {{
      const st = ev.status || 'unverified';
      const dateStr = ev.session_date || ev.date || '';
      const sid = ev.session_id || 'missing-id';
      const hasSnippet = Boolean(ev.snippet);
      const note = ev.status === 'wrong_session' && ev.actual_session_id
        ? `Found in ${{esc(ev.actual_session_id)}}`
        : (ev.session_title ? esc(ev.session_title) : '');
      return `
        <div class="receipt st-${{esc(st)}}" data-receipt>
          <p class="receipt-quote">&ldquo;${{esc(ev.quote)}}&rdquo;</p>
          <div class="receipt-foot">
            <div class="receipt-meta">
              ${{statusBadge(st)}}
              <span class="sid">${{esc(sid)}}</span>
              ${{dateStr ? `<span>${{esc(dateStr)}}</span>` : ''}}
              ${{note ? `<span>${{note}}</span>` : ''}}
            </div>
            ${{hasSnippet ? '<button class="receipt-toggle" type="button" data-toggle-snippet>Show transcript context</button>' : ''}}
          </div>
          ${{hasSnippet ? `<pre class="receipt-snippet">${{esc(ev.snippet)}}</pre>` : ''}}
        </div>
      `;
    }}).join('') + '</div>';
  }}

  function filterItems(items, isLoop) {{
    return (items || []).filter(item => {{
      if (state.verifiedOnly && (item.verified_count || 0) === 0) return false;
      if (state.highOnly && isLoop && (item.severity || '').toLowerCase() !== 'high') return false;
      return true;
    }});
  }}

  function renderFindingList(items, kind) {{
    const filtered = filterItems(items, kind === 'loop');
    if (!filtered.length) {{
      return '<div class="empty-note">No items match the current view.</div>';
    }}
    return filtered.map((item) => {{
      const sev = (item.severity || 'medium').toLowerCase();
      const sevClass = kind === 'loop' ? `sev-${{sev}}` : 'sev-medium';
      const months = Array.from(itemMonths(item)).join(',');
      const vBadge = `${{item.verified_count || 0}}/${{item.evidence_count || 0}} verified`;
      const vPillClass = (item.verified_count || 0) === (item.evidence_count || 0) && (item.evidence_count || 0) > 0
        ? 'pill-ok' : ((item.verified_count || 0) > 0 ? 'pill-warn' : 'pill-bad');

      let extra = '';
      if (kind === 'drift') {{
        extra = `
          <div class="drift-pair">
            <div class="drift-box"><div class="drift-label">Earlier stance</div>${{esc(item.early_stance)}}</div>
            <div class="drift-box"><div class="drift-label">Later stance</div>${{esc(item.later_stance)}}</div>
          </div>
        `;
      }}
      const ruleHtml = item.proposed_rule
        ? `<div class="rule-callout"><strong>Proposed rule:</strong> ${{esc(item.proposed_rule)}}</div>`
        : '';
      const subBadge = item.occurrences_est
        ? `<span class="pill pill-low">${{esc(item.occurrences_est)}}</span>`
        : (item.last_seen ? `<span class="pill pill-low">Last seen ${{esc(item.last_seen)}}</span>` : '');

      return `
        <article class="finding ${{sevClass}}" data-months="${{esc(months)}}">
          <div class="finding-top">
            <h3 class="finding-title">${{esc(item.title)}}</h3>
            <div class="finding-badges">
              ${{kind === 'loop' ? `<span class="pill pill-${{sev}}">${{esc(sev)}} severity</span>` : ''}}
              ${{subBadge}}
              <span class="pill ${{vPillClass}}">${{vBadge}}</span>
            </div>
          </div>
          ${{item.summary ? `<p class="finding-body">${{esc(item.summary)}}</p>` : ''}}
          ${{extra}}
          ${{ruleHtml}}
          ${{renderEvidence(item.evidence)}}
        </article>
      `;
    }}).join('');
  }}

  function renderRail() {{
    const rep = activeReport();
    const v = rep.verification || {{}};
    const run = rep.run || {{}};
    const usage = run.usage || {{}};
    const pct = Math.round((v.verification_rate || 0) * 100);
    const rateCls = pct >= 85 ? 'good' : (pct >= 60 ? 'warn' : 'bad');
    const cached = (usage.prompt_tokens_details && usage.prompt_tokens_details.cached_tokens) || 0;

    document.getElementById('rail-ledger').innerHTML = `
      <div class="ledger-title">Verification ledger</div>
      <div class="ledger-row"><span class="ledger-k">Prompt tokens</span><span class="ledger-v">${{fmtInt(usage.prompt_tokens || Math.round((run.input_chars || 0)/3.7))}}</span></div>
      ${{cached ? `<div class="ledger-row"><span class="ledger-k">Cache hit</span><span class="ledger-v good">${{fmtInt(cached)}}</span></div>` : ''}}
      <div class="ledger-row"><span class="ledger-k">Latency</span><span class="ledger-v">${{run.seconds ?? '—'}}s</span></div>
      <div class="ledger-row"><span class="ledger-k">Verbatim quotes</span><span class="ledger-v ${{rateCls}}">${{v.verified || 0}} / ${{v.total || 0}} (${{pct}}%)</span></div>
      <div class="ledger-row"><span class="ledger-k">Sessions cited</span><span class="ledger-v">${{v.unique_verified_sessions || 0}}</span></div>
      <div class="ledger-row"><span class="ledger-k">Multi-session loops</span><span class="ledger-v">${{v.multi_session_verified_loops || 0}}</span></div>
      <div class="ledger-row"><span class="ledger-k">Verified date span</span><span class="ledger-v">${{v.verified_span_days || 0}} days</span></div>
    `;

    const sections = [
      ['#sec-ablation', 'Full context vs BM25', DATA.retrieval ? '2 modes' : null],
      ['#sec-loops', 'Friction loops', (rep.friction_loops || []).length],
      ['#sec-patch', 'AGENTS.md patch', (activePatch().match(/^- \\*\\*/gm) || []).length + ' rules'],
      ['#sec-abandoned', 'Abandoned threads', (rep.abandoned_threads || []).length],
      ['#sec-drift', 'Contradictions & drift', (rep.contradictions_and_drift || []).length],
      ['#sec-blind', 'Workflow blind spots', (rep.blind_spots || []).length],
    ].filter(x => x[2] !== null);

    document.getElementById('rail-nav').innerHTML = sections.map(([href, label, count]) =>
      `<a class="nav-link" href="${{href}}"><span>${{label}}</span><span class="nav-count">${{count}}</span></a>`
    ).join('');
  }}

  function renderTimeline(rep) {{
    const monthly = DATA.meta.monthly_counts || [];
    if (!monthly.length) return '';
    const maxN = Math.max(...monthly.map(x => x[1]), 1);
    const cited = citedMonthsOf(rep);
    const cols = monthly.map(([ym, n]) => {{
      const h = Math.max(10, Math.round((n / maxN) * 56));
      const isCited = cited.has(ym);
      return `
        <div class="t-col ${{isCited ? 'cited' : ''}}" data-ym="${{esc(ym)}}" title="${{esc(ym)}}: ${{n}} sessions">
          <div class="t-bar-wrap"><div class="t-bar" style="height:${{h}}px"></div></div>
          <span class="t-label">${{esc(ym.slice(2))}}</span>
        </div>
      `;
    }}).join('');
    return `
      <div class="timeline-box">
        <div class="timeline-head">
          <span class="timeline-caption">Corpus activity across ${{monthly.length}} months (${{fmtInt(DATA.meta.sessions)}} sessions)</span>
          <span class="timeline-hint">Hover any finding below to highlight the months its receipts span</span>
        </div>
        <div class="timeline-bars" id="timeline-bars">${{cols}}</div>
      </div>
    `;
  }}

  function renderAblation() {{
    if (!DATA.retrieval) return '';
    const f = DATA.full;
    const r = DATA.retrieval;
    const fv = f.verification || {{}};
    const rv = r.verification || {{}};
    const fu = (f.run && f.run.usage) || {{}};
    const ru = (r.run && r.run.usage) || {{}};
    return `
      <section class="sheet" id="sec-ablation">
        <div class="sec-head">
          <h2 class="sec-title">One Savant call vs BM25 retrieval</h2>
          <span class="sec-note">Same prompt, same model, same verbatim verifier — only the context window changes</span>
        </div>
        <div class="ablation-grid">
          <div class="ablation-col winner">
            <div class="ablation-name">
              <span>Full history in one Savant call</span>
              <span class="pill pill-ok">Full context</span>
            </div>
            <p class="ablation-sub">Entire ${{fmtInt(DATA.meta.sessions)}}-session record sent together (${{esc(DATA.meta.first_date)}} to ${{esc(DATA.meta.last_date)}})</p>
            <div class="ablation-metrics">
              <div class="metric-cell"><div class="metric-val">${{fmtInt(fu.prompt_tokens || DATA.meta.est_tokens)}}</div><div class="metric-lbl">Prompt tokens</div></div>
              <div class="metric-cell"><div class="metric-val">${{fv.verified || 0}} / ${{fv.total || 0}}</div><div class="metric-lbl">Verbatim-verified quotes</div></div>
              <div class="metric-cell"><div class="metric-val">${{fv.multi_session_verified_loops || 0}}</div><div class="metric-lbl">Multi-session friction loops</div></div>
              <div class="metric-cell"><div class="metric-val">${{fv.verified_span_days || 0}} days</div><div class="metric-lbl">Verified timeline span</div></div>
            </div>
          </div>
          <div class="ablation-col">
            <div class="ablation-name">
              <span>BM25 top-16 passages</span>
              <span class="pill pill-low">Short-context RAG</span>
            </div>
            <p class="ablation-sub">Top keyword-retrieved chunks from 5 diagnostic queries over the same transcript</p>
            <div class="ablation-metrics">
              <div class="metric-cell"><div class="metric-val">${{fmtInt(ru.prompt_tokens || Math.round(((r.run && r.run.input_chars) || 0)/3.7))}}</div><div class="metric-lbl">Prompt tokens</div></div>
              <div class="metric-cell"><div class="metric-val">${{rv.verified || 0}} / ${{rv.total || 0}}</div><div class="metric-lbl">Verbatim-verified quotes</div></div>
              <div class="metric-cell"><div class="metric-val">${{rv.multi_session_verified_loops || 0}}</div><div class="metric-lbl">Multi-session friction loops</div></div>
              <div class="metric-cell"><div class="metric-val">${{rv.verified_span_days || 0}} days</div><div class="metric-lbl">Verified timeline span</div></div>
            </div>
          </div>
        </div>
      </section>
    `;
  }}

  function renderMain() {{
    const rep = activeReport();
    const meta = DATA.meta || {{}};
    const sourcesStr = Object.entries(meta.sources || {{}}).map(([k, v]) => `${{k}} (${{v}})`).join(', ');

    document.getElementById('main-content').innerHTML = `
      <header class="sheet masthead">
        <div class="masthead-meta">
          <span><strong>${{fmtInt(meta.sessions)}}</strong> sessions</span>
          <span><strong>${{fmtInt(meta.human_turns)}}</strong> operator turns</span>
          <span><strong>${{esc(meta.first_date || '—')}}</strong> to <strong>${{esc(meta.last_date || '—')}}</strong></span>
          ${{sourcesStr ? `<span>Sources: <strong>${{esc(sourcesStr)}}</strong></span>` : ''}}
        </div>
        <h1 class="headline">${{esc(rep.headline || 'Agent Autopsy Report')}}</h1>
        <p class="summary-prose">${{esc(rep.executive_summary || '')}}</p>
        ${{renderTimeline(rep)}}
        <div class="controls">
          ${{DATA.retrieval ? `
            <div class="segmented" role="tablist" aria-label="Context mode">
              <button class="seg-btn ${{state.mode === 'full' ? 'active' : ''}}" data-mode="full" type="button">Full context (Savant)</button>
              <button class="seg-btn ${{state.mode === 'retrieval' ? 'active' : ''}}" data-mode="retrieval" type="button">BM25 retrieval baseline</button>
            </div>
          ` : '<div></div>'}}
          <div class="filter-group">
            <button class="chip ${{state.verifiedOnly ? 'active' : ''}}" id="chip-verified" type="button">Verified receipts only</button>
            <button class="chip ${{state.highOnly ? 'active' : ''}}" id="chip-high" type="button">High-severity loops only</button>
          </div>
        </div>
      </header>

      ${{renderAblation()}}

      <section class="sheet" id="sec-loops">
        <div class="sec-head">
          <h2 class="sec-title">Recurring friction loops</h2>
          <span class="sec-note">Mistakes and repeated corrections across multiple sessions</span>
        </div>
        ${{renderFindingList(rep.friction_loops, 'loop')}}
      </section>

      <section class="sheet" id="sec-patch">
        <div class="sec-head">
          <div>
            <h2 class="sec-title">Compiled AGENTS.md patch</h2>
            <span class="sec-note">Drop-in rules compiled directly from verified friction loops</span>
          </div>
          <div class="patch-actions">
            <button class="btn btn-primary" id="btn-copy-patch" type="button">Copy Markdown</button>
            <button class="btn" id="btn-dl-patch" type="button">Download AGENTS.md</button>
          </div>
        </div>
        <pre class="patch-pre" id="patch-code">${{esc(activePatch())}}</pre>
      </section>

      <section class="sheet" id="sec-abandoned">
        <div class="sec-head">
          <h2 class="sec-title">Abandoned and unfinished threads</h2>
          <span class="sec-note">Work started and dropped before resolution</span>
        </div>
        ${{renderFindingList(rep.abandoned_threads, 'abandoned')}}
      </section>

      <section class="sheet" id="sec-drift">
        <div class="sec-head">
          <h2 class="sec-title">Contradictions and drift</h2>
          <span class="sec-note">Preferences, tools, or instructions that shifted over time</span>
        </div>
        ${{renderFindingList(rep.contradictions_and_drift, 'drift')}}
      </section>

      <section class="sheet" id="sec-blind">
        <div class="sec-head">
          <h2 class="sec-title">Workflow blind spots</h2>
          <span class="sec-note">Repeated manual chores worth turning into a script or skill</span>
        </div>
        ${{renderFindingList(rep.blind_spots, 'blind')}}
      </section>

      <footer class="colophon">
        <span>Generated by Longhand · Built with SubQ Savant</span>
        <span>Every quote checked deterministically against the raw transcript on disk.</span>
      </footer>
    `;

    wireEvents();
  }}

  function wireEvents() {{
    document.querySelectorAll('[data-mode]').forEach(btn => {{
      btn.addEventListener('click', () => {{
        state.mode = btn.getAttribute('data-mode');
        renderAll();
      }});
    }});

    const cv = document.getElementById('chip-verified');
    if (cv) cv.addEventListener('click', () => {{ state.verifiedOnly = !state.verifiedOnly; renderAll(); }});

    const ch = document.getElementById('chip-high');
    if (ch) ch.addEventListener('click', () => {{ state.highOnly = !state.highOnly; renderAll(); }});

    document.querySelectorAll('[data-toggle-snippet]').forEach(btn => {{
      btn.addEventListener('click', () => {{
        const box = btn.closest('[data-receipt]');
        const open = box.classList.toggle('open');
        btn.textContent = open ? 'Hide transcript context' : 'Show transcript context';
      }});
    }});

    const bars = document.querySelectorAll('#timeline-bars .t-col');
    document.querySelectorAll('.finding[data-months]').forEach(el => {{
      const ms = new Set((el.getAttribute('data-months') || '').split(',').filter(Boolean));
      el.addEventListener('mouseenter', () => {{
        bars.forEach(b => b.classList.toggle('active', ms.has(b.getAttribute('data-ym'))));
      }});
      el.addEventListener('mouseleave', () => {{
        bars.forEach(b => b.classList.remove('active'));
      }});
    }});

    const copyBtn = document.getElementById('btn-copy-patch');
    if (copyBtn) {{
      copyBtn.addEventListener('click', async () => {{
        try {{
          await navigator.clipboard.writeText(activePatch());
          copyBtn.textContent = 'Copied';
          setTimeout(() => {{ copyBtn.textContent = 'Copy Markdown'; }}, 1800);
        }} catch {{
          copyBtn.textContent = 'Select and copy below';
        }}
      }});
    }}

    const dlBtn = document.getElementById('btn-dl-patch');
    if (dlBtn) {{
      dlBtn.addEventListener('click', () => {{
        const blob = new Blob([activePatch()], {{ type: 'text/markdown;charset=utf-8' }});
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'AGENTS.md';
        a.click();
        URL.revokeObjectURL(url);
      }});
    }}
  }}

  function renderAll() {{
    renderRail();
    renderMain();
  }}

  renderAll();
  if (location.hash) {{
    const target = document.querySelector(location.hash);
    if (target) target.scrollIntoView({{ behavior: 'instant', block: 'start' }});
  }}
}})();
</script>
</body>
</html>
"""
