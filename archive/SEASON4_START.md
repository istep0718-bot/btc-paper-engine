# Season 4 Start — V21.0 APEX Upgrade + $1,000 Balance Reset

- Reset executed: 2027-01-01 (owner decision: deploy V21.0 APEX + $1,000 fresh start)
- Balance before reset: $877.87 (Season 3, initial $1,000.00, peak $1,000.57, realized PnL -$122.24, max drawdown 12.26%, 133 records)
- Balance after reset: $1,000.00 (`equity` / `initial_equity` / `peak_equity` / `daily_start_equity` = 1000.0; `realized_pnl`, `max_drawdown_pct`, daily/streak counters reset idempotently on first V21.0 APEX cycle)
- Engine upgrade: `BTC_PAPER_V21_0_APEX_2026-12-31` (Setup H: 4h Donchian-55 + ATR expansion + 1d macro trend EMA20/50 + ER10 >= 0.30 + funding crowding guard + 1.60% hard SL cap + 4-bar early breakout failure exit + dual Donchian-20 / Chandelier-3.2 trail, 20d max hold)
- Stage 0 Window W2 activated: `STAGE0_W2_STARTED_AT = "2027-01-01"`
- Open position at reset: none (`position: null`)
- Season 3 full final state: `archive/season3_state.json`
- Fixed owner conditions preserved: leverage 40x, allocated margin 25–50%, `PAPER_NEVER_STOP = True`, paper only.
- NOT reset: trade history, all-time stats, shadow (G–M), REV V1/V2, `rev_eval`, `predict15`, copy/consensus tracking.
