# Handoff notes (read first when resuming)

> **PROJECT ENDED by the owner on 2026-12-07.** All its scheduled tasks are DISABLED (not deleted):
> "Paper trading daily run", "Paper trading backup run", "Weekly discovery research batch". Do no further
> research, paper runs or orders, and do not re-enable anything, unless the owner explicitly restarts the project.
> Final state: 5 discovery batches (2,454 ideas) + 21 Phase 4 hypotheses; one VALIDATED strategy (H4-17, SPY RSI2).
> Paper account at the end: equity $99,943.89, 3 SPY @ 738.41 still held, no open orders.

## Project rules (from the owner)
- Simulation only. Never place live trades, connect brokerage accounts, transfer
  funds, buy data, or change account settings without explicit permission.
- Ask only for: major architecture changes, paid services, account creation/access,
  financial commitments, live trading. Make routine research decisions autonomously.
- Owner has limited programming/trading experience: explain decisions plainly.
- Hypothetical account size: $5,000 (also study other sizes).
- Follow docs/RESEARCH_PROTOCOL.md strictly. Log every hypothesis and trial,
  including failures. Keep "candidates" separate from "validated".

## Where things are
- Architecture: docs/ARCHITECTURE.md · Protocol: docs/RESEARCH_PROTOCOL.md · Engine: docs/ENGINE.md · Validation: docs/VALIDATION.md · Paper: docs/PAPER_TRADING.md
- Progress: docs/ROADMAP.md · Decisions: docs/DECISIONS.md
- Registry schema: src/lab/registry/schema.sql
- Market data lives in `data/` (gitignored) and must be re-downloadable via ingestors.

## Environment
- Python 3.12+, managed with `uv` (`uv sync`, `uv run pytest`).
- Cloud containers are ephemeral: commit docs, code, and registry exports.

## Data quick start
- Environment `ai-trading-research-lab` (cloud) allows the data hosts; see docs/DATA.md.
- `uv sync --extra dev && uv run lab ingest all && uv run lab quality && uv run pytest`
- Downloads are resumable; ~370 MB for crypto + ETFs.

## Current state
- Phase 0 complete (2026-11-08).
- Phase 1 complete except forex download: Dukascopy returns HTTP 429 to this cloud
  network (DECISIONS D-007). Retry `uv run lab ingest all --only dukascopy` later.
- Phase 2 complete (2026-11-08): engine, costs, metrics, look-ahead detectors, registry
  integration, 84 tests. See docs/ENGINE.md (incl. limitations) and
  reports/phase2_engine_validation.md.
- Phase 3 complete (2026-11-17): validation toolkit + promotion pipeline (docs/VALIDATION.md,
  reports/phase3_calibration.md). Evaluate ideas with `lab.validation.evaluate.evaluate` or
  `lab evaluate`; it records everything and writes reports/strategies/<hypothesis>.md.
- Phase 4 complete (2026-11-17): 21 hypotheses (scripts/phase4_batch.py, research/hypotheses/),
  2 candidates H4-17 (SPY RSI2) and H4-02 (BTC 50d trend), 19 rejected. reports/phase4_summary.md.
- Vault tests done (D-021): H4-17 VALIDATED (first validated strategy), H4-02 REJECTED. Vault is now
  used for both; never re-run them.
- Paper trading LIVE ON PAPER since 2026-11-17 (D-022): first order H4-17 buy 6 SPY at the open;
  H4-17 status PAPER. Weekday scheduled task "Paper trading daily run" (08:40 New York) wakes the
  standing cloud session "Paper trading daily runs" (repo attached, can push), which runs
  `lab paper run --submit` from branch claude/stoic-newton-2p27ri and commits the journal there.
  Don't use the task's manual "run now": it spawns a repo-less session; message the standing session.
  If that branch is merged/renamed, update the scheduled task's prompt. 3-month evaluation after
  2027-02-17. NEVER add live trading without explicit permission.
- 2026-12-03: owner asked to STOP the daily paper runs. Scheduled tasks "Paper trading daily run" and
  "Paper trading backup run" are DISABLED (not deleted). Do not run `lab paper run` or re-enable them unless
  the owner asks. At that point H4-17 still held 3 SPY @ 738.41 with a sell (opg) queued for the 2026-12-03 open.
- Paper fixes (D-024): partial-entry top-ups use "day" market orders; backup scheduled task "Paper trading
  backup run" at 09:05 New York repeats the daily run only if the 08:40 one left no journal entry.
- Phase 5 discovery engine (D-025..D-028, docs/DISCOVERY.md): generated rule ideas, pooled event-study screen with
  batch-wide FDR, parallel full evaluation, auto-promotion (vault once → VALIDATED → configs/deployment.yaml,
  equal split, one strategy per symbol, ETFs only). Batches D5-01 (714), D5-02 (714), D5-03 (420), D5-04 (354), D5-05 (252, calendar + regime): 0 candidates so far.
  Scheduled task "Weekly discovery research batch" (Saturdays 14:23 New York) designs, pre-registers, runs and
  reports a NEW batch each week in this standing session. Never re-run a finished batch or tweak a near miss.
- Next: Phase 6 dashboard; crypto paper trading (24/7) if a crypto strategy validates.

## Validation conventions (do not break)
- Validation split: one look per hypothesis (enforced). Changed rules = new hypothesis.
- Deflated Sharpe counts ALL trials in the hypothesis family: keep families meaningful.
- Synthetic test data must come from `lab.validation.synthetic.path_bars` (path-consistent bars).

## Engine conventions (do not break)
- Research runs go through `lab.research.run_experiment` (records everything, checks look-ahead).
- Signals at bar t fill at the next bar's open; stop beats target in the same bar; no leverage
  by default; vault only via stage="vault" once per hypothesis.
- Registry: research/registry.sqlite (gitignored) + research/registry/*.jsonl (committed,
  append-only; the DB is rebuilt from it on a fresh machine). Run `Registry().export()` after
  research and commit the JSONL files.
