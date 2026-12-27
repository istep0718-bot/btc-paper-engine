# Season 3 Start — Balance Reset + Margin Band Restore

- Reset executed: 2026-12-27T11:44:08.349453+00:00 (owner decision 2026-12-27 20:42-20:43 JST)
- Balance before reset: $784.63 (season 2, initial $1000.00)
- Balance after reset: $1,000.00 (equity / initial_equity / peak_equity = 1000.0; realized_pnl, max_drawdown_pct, daily_start_equity reset)
- Margin band restored: leverage 40x, allocated margin clamped to 25-50% of equity (BUILD BTC_PAPER_V20_21_PRO_MARGIN_BAND_2026-12-27). Cost filter (SL<0.70% skip) and entry_rsi/atr_percentile recording kept.
- Open position at reset: LONG F opened 2026-12-27T10:30:43Z, NOT closed, carries over unchanged
- Season 2 full final state: `archive/season2_state.json`
- NOT changed: trade history, stats, signal definitions, shadow/predict subsystems. Paper only; live money still requires Stage 0 passage.
