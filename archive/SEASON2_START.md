# Season 2 Start — Balance Reset Record

- Reset executed: 2026-12-09 (dashboard cyberpunk-neon renewal)
- Balance before reset: $30.093173951198224 (initial $100.00, peak $192.71104141547994, realized PnL −$69.88976923006213, max drawdown 84.38430214991256%, 109 records, win rate 55.96%, PF 0.735)
- Balance after reset: $1,000.00 (equity / initial_equity / peak_equity set to 1000.0; realized_pnl, max_drawdown_pct, daily_start_equity reset accordingly)
- Season 1 full final state: `archive/season1_state.json` (verbatim copy of state.json at reset time); summary also in `docs/season1.json`
- Changed: balance scalars and season markers only.
- NOT changed: strategy parameters, signal definitions, Stage 0 measurement definitions (W1 window continues on all-time counters), trade history, stats, predict15 and all shadow/copy subsystems, leverage 40x, margin 25–50%, PAPER_NEVER_STOP (no auto-stop of any kind added anywhere).
