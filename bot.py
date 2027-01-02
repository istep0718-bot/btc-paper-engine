#!/usr/bin/env python3
"""
BTC Paper Engine V20.0 PRO
Professional-grade discretionary-style systematic paper trading.

- Public market data only (Hyperliquid public info API).
- Paper trading only. No wallet, private keys, or live orders.
- Standard library only.

Design pillars (fixing V19.x fatal flaws):
  * Regime classification (ADX / ATR percentile / BB width) gates setups.
  * Market structure: swings, S/R zones, minimum 1.5R room to opposing zone.
  * Setup-separated strategies (A pullback / B breakout / C range fade),
    each trade tagged and measured separately.
  * Confluence scoring incl. cost filter (expected move must dwarf costs).
  * Exit redesign: structural stop, thin/late staged
    partials at +1.5R / +3R (20% each, 60% runner), wide Chandelier
    trail (ATR x 3.5) with a +1R profit floor, trend-flip runner exit,
    24h max hold extendable to 72h while the trend cooperates, time stop.
    (V20.2: exits re-tuned to let winners run, per user direction.)
  * Unified risk: effective risk 5% of equity, DD throttle, daily stop
    count / daily loss lock, consecutive-loss cooldown.
  * Complete trade records: build, setup, regime, score breakdown,
    entry/stop/targets, planned risk, MFE/MAE, fees, funding, R multiple.
  * Realistic fills: stop fills use the worse of stop vs candle close
    plus extra slippage; marked equity is net of estimated exit costs.
  * Setup D (V20.3): copy trading. A vetted Hyperliquid trader list
    (COPY_TRADERS, see copy_research.json) is polled every cycle; a
    fresh BTC open / direction flip by a tracked trader generates a
    same-direction entry under every house rule (5% effective risk,
    structural stop, event-risk filter, DD throttle, daily locks,
    V20.2 exit engine). If the source closes or flips away, the copy
    position is closed (COPY_SOURCE_EXIT). Traders are re-evaluated
    daily and auto-disabled on inactivity or performance decay.
  * V20.4: (1) DD throttle no longer vetoes Setup D outright: in the
    DD >= 20% band copy entries still run at the throttled x0.25 risk
    (only the DD >= 30% hard pause stops them), because the legacy
    drawdown was inherited from pre-V20 builds and vetoing the copy
    channel entirely threw away its best signals (2026-10-30: a
    tracked trader's 81,199 short was detected fresh three times and
    skipped every time). (2) Setup F: trend continuation. A/B demand
    a precise shape (anchor pullback / high-volume range break); in a
    one-way trend day neither forms and the engine sat out a -6.7%
    move with 0/0 scores all day. F enters an established, fully
    aligned trend on a momentum trigger with exhaustion guards.
  * V20.5: Setup E (trader consensus), originally built on the
    pre-F V20.3 line, is ported onto this V20.4 base so it runs
    alongside Setup F and the V20.4 copy-DD exception. A pool of
    ten vetted Hyperliquid traders (CONSENSUS_TRADERS, see
    consensus_selection.json) is polled every cycle; when at least
    five of them hold a BTC position and >= 80% of those positions
    point the same way, the bot enters in that direction under the
    same house rules as Setup D. The position is closed when the
    held side's share of positioned traders falls below 50%
    (CONSENSUS_LOST) or the opposite side reaches 80%
    (CONSENSUS_FLIP); the V20.2 exit engine runs in parallel as
    always. Priority: house setups A/B/C/F > E (consensus) > D
    (single-trader copy). E gets the same DD treatment as D: in
    the DD >= 20% band it still runs at the throttled x0.25 risk,
    and only the DD >= 30% hard pause stops it. Pool members get
    the same daily re-evaluation / auto-disable as Setup D, and E
    stops opening new positions when the enabled pool drops below
    seven.
  * V20.6: Setup E gets its own cost-filter multiple
    (COST_FILTER_MULT_E = 1.5x, vs the shared COST_FILTER_MULT =
    2.0x; user-approved 2026-11-01). The cost filter uses the
    structural stop distance as the unit of expected movement, but
    E's expected move is the vetted-trader consensus itself (in
    the 45-day reconstruction its winners held for days and ran
    several percent), so the stop distance systematically
    understates it -- a category mismatch. The shared 2.0x is also
    structurally unreachable in low-volatility cycles: the stop is
    clamped to <= 2.6 x ATR, so once ATR falls below ~0.146% of
    price the required 2.0x distance exceeds the clamp and every
    setup is vetoed on structure alone (2026-11-01: ATR $88 =
    0.113% of price, required distance $296 vs clamp cap $229,
    while the consensus sat at 100% SHORT all day). Only E is
    relaxed -- its entry premise does not depend on that 15m
    distance -- and A/B/C/D/F keep 2.0x so their running
    measurement series stay comparable. E has no live trades yet,
    so its measurement starts cleanly at 1.5x; the rejection
    reason keeps the "コストフィルター（...）" form and now
    records the multiple that was applied.
  * V20.7: the +1R breakeven stop move is removed (user direction
    2026-11-03: "take-profit is too fast"). The BE move fired
    before TP1 (1.5R) and glued the stop to entry + costs, so
    ordinary pullbacks killed the runner at ~breakeven right
    after (or even before) the first partial: e.g. the 2026-11-02
    Setup E short took TP1 (+$0.09 on the 20% slice) and the
    remaining 80% was stopped at breakeven 15 minutes later,
    netting ~zero on a trade that had run +1.5R. That contradicts
    the house style (thin partials, let runners run maximally).
    From V20.7 a position keeps its structural stop until the
    post-TP1 Chandelier trail (ATR x 3.5) or the profit floor
    (MFE >= +2R -> stop may not fall below entry +/- 1R) lifts
    it; stops still only ever move in the trade's favor. Entry
    logic, setups, risk and the staged partial fractions are
    unchanged. Positions opened under V20.6 or earlier keep the
    stop they already have (never loosened); be_moved /
    BREAKEVEN_STOP remain only as legacy labels for those.
    V20.7 also adds runner room (RUNNER_ROOM_R = 0.5): at TP1
    depth the raw Chandelier candidate (best -/+ 3.5 x ATR)
    sits ~at entry because 1.5R ~= 3.5 x ATR, so removing the
    breakeven move alone would still leave the stop glued to
    entry via the trail. Until the profit floor arms, the
    trail may therefore not pull the stop tighter than entry
    -/+ 0.5R: after TP1 the worst case is ~scratch overall
    (+0.3R locked by TP1 vs -0.5R x 80% runner), while a full
    retracement to entry can no longer kill the runner.
  * V20.8: PAPER_NEVER_STOP (user direction 2026-11-03: this is
    a simulation, so make it never stop, to keep verifying).
    Every mechanism that halted entries is now alert-only in
    paper mode: the DD >= 30% hard pause, the daily loss lock,
    the daily stop-count lock, the consecutive-loss cooldown,
    the Setup E DD veto, and the DD >= 20% "setup A only"
    restriction. Threshold crossings are still recorded as
    events (DRAWDOWN_LIMIT_CROSSED / DAILY_LOSS_LIMIT_CROSSED /
    DAILY_STOP_LIMIT_CROSSED / CONSECUTIVE_LOSS_ALERT) and all
    DD / daily statistics keep updating, so the dashboard keeps
    showing the same health picture -- the engine just keeps
    trading through it. Risk sizing throttles (DD x0.5 / x0.25,
    post-cooldown x0.5) are unchanged: they scale size, they do
    not stop measurement. Locks inherited from a pre-V20.8 state
    file are cleared on the first run. For a future live build,
    set PAPER_NEVER_STOP = False to restore every halt.
  * V20.9: shadow measurement of the two round-4 watchlist signals
    (backtest-v4-results.md). Setup G = squeeze breakout (1h):
    Bollinger(20, 2.0) width of the previous bar at a 100-bar low,
    then a close outside the band; stop 1.5 x ATR(14). Setup H =
    Donchian-55 breakout (4h) with ATR-expansion confirmation
    (ATR(14) above its trailing 50-bar mean); stop 1.5 x ATR(14).
    Both are MEASUREMENT ONLY: they never open real paper
    positions, never touch equity / risk state / daily stats, and
    keep their records in the separate state["shadow"] namespace
    (positions, ledger, per-setup stats). Exits follow the round-3
    reference: initial stop or a single full take-profit at +1.5R
    (no time stop), with a 7-day horizon close, and the +1R / +1.5R
    / +2R first-hit outcomes recorded exactly as the round-4 screen
    measured them (66.7% for G, 52.3% for H, vs the 40.0% driftless
    fair line). The rules are the screen definitions verbatim --
    no re-tuning -- so forward evidence accumulates honestly until
    each setup has >= 40 forward shadow trades. Entry logic, risk
    and exits for setups A-F are unchanged from V20.8.
  * V20.10: shadow measurement of setup I (early long), added in
    the same fully isolated style as G / H. Motivation: in a
    down-to-up reversal the live A / F longs wait for the
    structure bias to flip UP, so their first long can lag the
    turn; I measures exactly that lead window. LONG only,
    evaluated once per main (15m) cycle from the live context
    snapshot: htf_bias UP, 1h and 15m trends UP, structure bias
    NOT yet UP (once structure has flipped it is A / F territory
    and I stays silent), relative volume >= 1.2 and price above
    VWAP. One shadow position at a time. Stop 1.5 x ATR(14) of
    the 15m candles; exits follow the same round-3 reference as
    G / H (no time stop, single full take-profit at +1.5R, 7-day
    horizon = 672 x 15m bars) and the +1R / +1.5R / +2R first-hit
    outcomes are recorded the same way. Judged, like G / H, once
    >= 40 forward shadow trades accumulate, by the +1.5R
    first-hit rate against the 40.0% driftless fair line.
    MEASUREMENT ONLY: I never opens a real paper position and
    never touches equity / risk state / daily stats; its records
    live in state["shadow"] alongside G / H. Entry logic, risk
    and exits for setups A-H are unchanged from V20.9.
  * V20.11: trader board for the dashboard (display only). The
    daily re-evaluations already cache each tracked trader's
    trailing-30d stats in state (Setup D book / consensus pool
    book "reeval" records); V20.11 adds a read-only projection of
    the consensus pool book (all ten CONSENSUS_TRADERS, BTC-only
    stats -- the pool's canonical record) into the dashboard
    payload as "trader_board": label, address, enabled (not
    auto-disabled), is_copy_target (the three Setup D traders),
    closes / win rate / realized PnL (30d), current BTC side,
    stats timestamp, plus a rank and tier computed for display:
    enabled members sort by win rate desc, ties by closes then
    realized PnL; ranks 1-7 are tier "kami7", the last enabled
    rank is "low", anything between is "mid"; auto-disabled
    members get no rank or tier. Members whose re-evaluation has
    not run yet report null stats (the dashboard shows them as
    pending). No state is written, no re-evaluation / consensus /
    copy logic changes, and the board never feeds back into any
    trading decision. Entry logic, risk and exits for setups A-I
    are unchanged from V20.10.
  * V20.13: shadow measurement of setup J (failed-breakdown
    reclaim long), added in the same fully isolated style as
    G / H / I. Motivation (owner request, 2026-11-15): on
    2026-11-15 BTC undercut to $61,970 and reclaimed to $65,200
    within 75 minutes; the live setups are trend-aligned by
    design and deliberately skip that bear-trap window, and the
    engine had no pattern detection for it at all. J measures
    exactly that window. LONG only, 15m bars, evaluated as a
    per-bar signal series (like G / H), so every newly closed
    bar is processed in order even when Actions runs are sparse
    -- the reclaim cannot slip through a scheduling gap.
    Definition (fixed -- do not re-tune): take a confirmed
    fractal swing low L (k=3, the swing_points definition used
    by market_structure). J fires on the first bar that closes
    back above L after (a) some bar's low undercut L -- the
    first such break after the swing was confirmed, with price
    having traded above L into the break -- (b) every close
    since the undercut stayed <= L, (c) the reclaim comes
    within 8 bars (2h) of the undercut bar, and (d) the reclaim
    bar's volume is >= 1.5x the mean of the prior 20 bars.
    Each swing low can fire at most once. One shadow position
    at a time. Stop 1.5 x ATR(14) of the 15m candles; exits
    follow the same round-3 reference as G / H / I (no time
    stop, single full take-profit at +1.5R, 7-day horizon =
    672 x 15m bars) and the +1R / +1.5R / +2R first-hit
    outcomes are recorded the same way. Judged, like G / H / I,
    once >= 40 forward shadow trades accumulate, by the +1.5R
    first-hit rate against the 40.0% driftless fair line.
    MEASUREMENT ONLY: J never opens a real paper position and
    never touches equity / risk state / daily stats; its
    records live in state["shadow"] alongside G / H / I. The
    Actions schedule already runs every 15 minutes and is
    unchanged; the main cycle's cadence, entry logic, risk and
    exits for setups A-I are unchanged from V20.12.
  * V20.14: shadow measurement of setup K (failed-breakout
    reclaim short), the exact mirror of setup J, added at the
    owner's request (2026-11-15: the reverse pattern must be
    measured too) in the same fully isolated style as
    G / H / I / J. SHORT only, 15m bars, evaluated as a per-bar
    signal series (like G / H / J). Definition (fixed -- do
    not re-tune): take a confirmed fractal swing high H (k=3,
    the swing_points definition used by market_structure). K
    fires on the first bar that closes back below H after
    (a) some bar's high broke above H -- the first such break
    after the swing was confirmed, with price having traded
    below H into the break -- (b) every close since the
    breakout stayed >= H, (c) the rejection comes within
    8 bars (2h) of the breakout bar, and (d) the rejection
    bar's volume is >= 1.5x the mean of the prior 20 bars.
    Each swing high can fire at most once. One shadow
    position at a time. Stop 1.5 x ATR(14) of the 15m candles
    (placed above entry, take-profit below, for shorts);
    exits follow the same round-3 reference as G / H / I / J
    (no time stop, single full take-profit at +1.5R, 7-day
    horizon = 672 x 15m bars) and the +1R / +1.5R / +2R
    first-hit outcomes are recorded the same way. Judged,
    like G / H / I / J, once >= 40 forward shadow trades
    accumulate, by the +1.5R first-hit rate against the
    40.0% driftless fair line. K is a separate setup rather
    than a second side inside J so that J's forward record
    (measurement started in V20.13) stays a pure long sample
    and each direction is judged on its own 40 trades.
    MEASUREMENT ONLY: K never opens a real paper position
    and never touches equity / risk state / daily stats; its
    records live in state["shadow"] alongside G / H / I / J.
    Entry logic, risk and exits for setups A-J are unchanged
    from V20.13.
  * V20.16: REV ENGINE V1 (reversal shadow), added at the
    owner's request (2026-11-21) in a separate module
    (rev_engine.py) rather than inside bot.py. REV-L catches
    the initial move of a crash-reversal long inside a
    downtrend and REV-S is its mirror; upper-timeframe
    counter-trend is allowed by design. bot.py only calls
    rev_engine.update_rev() after update_shadow() and adds
    dashboard["rev"] after make_dashboard(); both calls are
    wrapped so any REV failure is swallowed. REV reads only
    the candles / market data already fetched by the house
    cycle, writes only state["rev"], keeps its own virtual
    equity, and never touches house entries, exits, sizing,
    positions, equity or risk state. MEASUREMENT ONLY.
    Entry logic, risk and exits for setups A-F and shadow
    G-M are unchanged from V20.15.
  * V20.17: REV ENGINE V2 (reversal shadow, second engine),
    added at the owner's request (2026-11-22) in a separate
    module (rev_engine_v2.py). V2 generalises the reversal
    detector into three independent systems per side (L =
    the V1 pressure-peak definitions copied verbatim, A =
    bullish absorption candidate, F = fake-break recovery),
    keeps a full candidate ledger including unfired candidates
    for missed-move analysis, and separates RSI dynamics from
    the RSI level. REV V1 (rev_engine.py) is byte-identical
    and keeps running in parallel; V1 and V2 statistics are
    never mixed (state["rev"] vs state["rev2"],
    dashboard["rev"] vs dashboard["rev2"]). bot.py only calls
    rev_engine_v2.update_rev2() right after the REV V1 hook
    and adds dashboard["rev2"] right after dashboard["rev"];
    both calls are wrapped so any REV2 failure is swallowed.
    MEASUREMENT ONLY. Entry logic, risk and exits for setups
    A-F, shadow G-M and REV V1 are unchanged from V20.16.
  * V20.18: REV evaluation layer, added at the owner's
    request (2026-11-22) in a separate module
    (rev_evaluation.py). It is a pure observer of REV V1 and
    REV V2: it reads their ledgers plus the confirmed 15m
    candles and aggregates detection quality (fixed-definition
    reversal success by horizon, MFE / MAE and time-to-extreme)
    separately from virtual-trade profitability (expectancy R,
    R-based PF, max consecutive losses, 95% CIs), split by
    system category (A only / F only / A+F / L only / V1 /
    none), by regime at detection and by era (retro vs
    forward, never pooled). Detection logic, thresholds and
    success definitions of V1 / V2 are untouched; the layer
    writes only state["rev_eval"] and adds
    dashboard["rev_eval"] right after dashboard["rev2"].
    bot.py only calls rev_evaluation.update_eval() right
    after the REV V2 hook; the call is wrapped so any failure
    is swallowed. MEASUREMENT ONLY. Entry logic, risk and
    exits for setups A-F, shadow G-M, REV V1 and REV V2 are
    unchanged from V20.17.
  * V20.19 (owner-approved 2026-12-15, after Gemini review and
    round-trip aggregation): sizing-bug fix, three points only.
    (1) The V20.12 margin floor clamp (raised_min, margin forced
    up to 25% of equity) is abolished and base risk is fixed at
    1.0% of equity (RISK_PER_TRADE 0.05 -> 0.01; DD throttle and
    other multipliers only ever scale DOWN from 1%). Aggregation
    showed the strategy is ~breakeven in R (overall EV +0.008R,
    setup F +0.153R) while raised_min inflated effective risk
    to a median 6.18% / max 67.49% and destroyed dollar equity.
    Margin is now the isolated-margin requirement
    notional * max(1/LEVERAGE, sl_pct*1.5 + 0.0125), so the
    liquidation distance stays ~1.5x the stop distance plus the
    maintenance margin; wide stops post more margin instead of
    being skipped. Entries are skipped only when required
    margin exceeds 25% of equity (or notional < $10, as before).
    (2) Cost filter: candidates whose stop distance is < 0.70%
    of entry price are skipped (past 47 round trips: SL<0.70%
    was 21 trades, EV -0.066R, fees 0.144R/trade). Existing
    2.0x/1.5x cost filters unchanged. Shadow G-M do not share
    _finalize_candidate, so their measurement series is intact.
    (3) EXIT-A shadow comparison continues unchanged in the
    external exit_lab (frozen definition); promotion criterion
    is pre-registered there, not in this file.
    Entry RSI / ATR percentile are now recorded on candidate,
    position and trade records. Entry logic, exits, scoring,
    regime and transport are otherwise frozen. Applies to new
    entries only; open positions are untouched.
    Pre-registered failure criterion: if any of the first 20
    round trips after this build shows effective risk > 1.2%,
    it is an implementation bug and sizing must be stopped and
    fixed immediately. (Superseded by V20.21 below.)
  * V20.21 (owner decision 2026-12-27 20:42 JST, "restore the
    margin band to 25-50%"): the owner's fixed conditions are
    leverage 40x and margin 25-50% of equity. The V20.12 margin
    band clamp is restored: quantity is first decided from the
    1.0% risk budget (RISK_PER_TRADE and down-only multipliers
    unchanged), then clamped so allocated margin
    (notional / LEVERAGE) lands inside 25.0-50.0% of equity
    (raised to the floor / capped at the ceiling). Effective
    risk therefore expands above the nominal 1.0% whenever
    raised_min fires; clamp_action, effective_risk_pct and
    margin_pct are recorded on every sizing/position record so
    the expansion stays visible in the ledger. The V20.19 cost
    filter (skip stop distance < 0.70% of entry) and the
    entry_rsi / atr_percentile ledger recording are kept.
    Applies to new entries only; open positions are untouched.
    Paper only; live money still requires Stage 0 passage.
  * V20.22 (2026-12-28, owner instruction to modify after the
    05:30 JST F LONG stopped out in 15 minutes at -$120 with
    zone_room_r = 0.049): setup F only, both directions, new
    entries with zone_room_r < 0.5 are rejected. Corrected
    round trips: F zone<0.5 n=25 EV -0.410R win 24% vs
    zone>=0.5 n=9 EV +0.489R. F previously bypassed the
    1.5R zone gate entirely (momentum continuation through
    the zone); this adds a 0.5R floor, not the full 1.5R.
    Rejected F candidates are recorded as
    F_ZONE_GATE_REJECTED events (side, score, zone_room_r,
    entry/stop/TP) for forward falsification: if the
    rejected group runs EV >= 0 over its first 20 forward
    candidates, or beats the surviving group, re-examine
    the gate. Missing zone_room_r (no opposing zone on
    record) does not reject: past F round trips had no
    missing values, and blocking on a data gap would lose
    entries for a recording fault; an entered candidate
    still records zone_room_r = null in the ledger.
    Margin band, leverage, cost filter and
    PAPER_NEVER_STOP are unchanged.
  * V21.0 APEX (2026-12-31, quantitative Walk-Forward upgrade):
    replaces noisy 15m house entries (A/B/C/F/E/D) with Setup H
    (4h Donchian-55 Apex Breakout, the promoted evolution of the
    top-performing forward shadow Setup H):
      (1) Macro trend gate: daily (1d) EMA(20) vs EMA(50) +/- 0.1%
          eliminates counter-macro bear-market longs and bull-market
          shorts.
      (2) Signal on strictly closed 4h bars: close beyond prior 55
          bars' high/low with ATR(14) > trailing 50-bar mean
          (volatility expansion), Kaufman Efficiency Ratio(10) >= 0.30
          (clean directional move, rejects chop), and hourly funding
          crowding guard (|funding| < 0.03%/h on entry side).
      (3) 40x / 25-50% margin-safe stop architecture: structural stop
          1.5 x ATR(4h) filtered to raw [0.70%, 3.50%] of entry and
          hard-capped at 1.60% (bounding single-stop drawdown under
          fixed 40x / 25% margin to ~17% instead of 40-55%).
      (4) Asymmetric uncapped exit engine: checked on every 15m bar
          for exact stop fills, plus on every closed 4h bar for early
          breakout-failure exit (close back inside breakout level
          within first 4 x 4h bars while MFE < 1.0R), breakeven lock
          at MFE >= 1.3R, and dual monotonic trailing stop (tighter of
          4h 20-bar Donchian channel and best -/+ 3.2 x ATR_4h
          Chandelier) with 120 x 4h (20d) max hold to capture full
          fat-tail BTC trends.
    Walk-Forward validation on Hyperliquid BTC data (40x, 25-50%
    margin, exact fees/slippage/funding):
      - 2.3y (4h, 3 OOS eras): N=44, PF 2.85, AvgR +0.824R, 3/3 eras
        positive, $1,000 -> $14,894 (+1,389%); 10k bootstrap P(EV>0)
        97.8%; profitable even at 2.0x fee/slippage stress.
      - 7m (1h high-res + real funding): N=7, PF 10.71, DD 19.2%,
        $1,000 -> $8,280.
      - 52d (15m exact tick, vs V20.22 baseline $704 / DD 77.6%):
        $1,000 -> $6,527, DD 0.5%.
    Owner fixed conditions (40x leverage, 25-50% margin band,
    PAPER_NEVER_STOP=True, paper-only) and all shadow/REV/copy/
    consensus measurement subsystems are preserved unchanged.
  * V22.0 OMEGA (2027-01-02, frontier Walk-Forward upgrade over V21.0):
    five structural upgrades proved across 2.3y (4h, 3/3 OOS eras,
    2024/2025/2026 all positive), 7m (1h + real funding), 52d (15m),
    2.0x cost stress, and 10,000-trial Monte Carlo bootstrap:
      (1) Cross-Asset Market Breadth Gate (ETH + SOL 4h EMA20/50):
          requires at least one of ETH or SOL to align with the BTC
          breakout direction on closed 4h bars, filtering isolated
          BTC fake-out wicks while failing open on API errors.
      (2) Breakeven relaxation (1.3R -> 1.8R): prevents normal early
          pullbacks from stopping out major trends at scratch (+0.02R).
      (3) 4h-Close Profit Floor (+3.0R closed MFE -> +1.0R stop lock):
          locks profit only after a genuine 4h close confirms >= +3.0R,
          eliminating full givebacks without getting wicked out early.
      (4) Wider Chandelier runner trail (3.2 -> 3.6 x ATR_4h): rides
          multi-wave fat-tail trends through deeper mid-trend pullbacks.
      (5) Volatility-Targeted Sizing inside the owner-fixed 25-50%
          margin band: targets Kelly-optimal 18% effective risk when
          drawdown < 15% (clamped strictly to [25%, 50%]) and drops
          to the 25% floor when drawdown >= 15%.
    Validated results (40x, 25-50% margin, exact fees/slippage/funding):
      - 2.3y (4h): N=39, PF 3.31, AvgR +1.095R, t-stat 2.12, MaxCL 5,
        DD 64.3%, $1,000 -> $38,389 (+3,739%, CAGR 425%, Calmar 6.61);
        2024 +67.7%, 2025 +14.6%, 2026 +1,896.1%; 10k bootstrap
        P(EV>0)=99.20%, P(profit)=94.5%, p10=$1,891, Median=$35,488.
      - 7m (1h + real funding): N=6, Win 66.7%, PF 15.69, MaxCL 1,
        DD 20.6%, $1,000 -> $10,048 (+905%; $9,242 even at 2.0x cost).
      - 52d (15m exact): $1,000 -> $4,582 (+358%), closed DD 0.5%.
    Owner fixed conditions (40x, 25-50% margin, PAPER_NEVER_STOP=True,
    paper-only) and Season 4 ($1,000) / Stage 0 W2 remain intact.
"""

import json
import math
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BUILD = "BTC_PAPER_V22_0_OMEGA_2027-01-02"
API = "https://api.hyperliquid.xyz/info"
COIN = "BTC"

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "state.json"
DATA_FILE = ROOT / "docs" / "data.json"

# ============================================================
# CONFIGURATION
# ============================================================

INITIAL_EQUITY = 100.0

# Fixed leverage (position size is risk-based; leverage only sizes margin).
LEVERAGE = 40.0

# Base risk budget per trade (V20.19, kept in V20.21): 1.0% of
# equity at full stop-out (including estimated round-trip costs).
# DD throttle and other risk multipliers only ever scale DOWN from
# this base. NOTE (V20.21): the margin band clamp below is applied
# AFTER this quantity decision and can raise the final quantity,
# so effective risk on new entries can exceed the nominal 1.0%.
# The expansion is recorded via clamp_action / effective_risk_pct
# / margin_pct on every sizing record.
RISK_PER_TRADE = 0.01

# Margin model (V20.21, owner fixed conditions restored
# 2026-12-27): leverage 40x and allocated margin clamped into
# 25.0-50.0% of equity. Allocated margin is notional / LEVERAGE;
# the risk-based quantity is capped at the band ceiling, then
# raised to the band floor when it falls below it (raised_min /
# capped_max, as in V20.12).
MIN_MARGIN_FRACTION = 0.25
MAX_MARGIN_FRACTION = 0.50
MAINTENANCE_MARGIN_RATE = 0.0125
# Cost filter (V20.19): skip candidates whose stop distance is
# narrower than this fraction of entry price (fees dominate).
MIN_SL_DISTANCE_PCT = 0.0070

FEE_RATE = 0.0005            # taker fee per side (paper model)
SLIPPAGE_RATE = 0.0002       # base slippage per side
STOP_EXTRA_SLIPPAGE = 0.0005  # extra adverse slippage assumed on stop fills

# Round-trip cost rate per unit of notional (entry+exit fee & slippage,
# plus the extra stop slippage). Used for BE offset and the cost filter.
ROUND_TRIP_COST_RATE = 2 * FEE_RATE + 2 * SLIPPAGE_RATE + STOP_EXTRA_SLIPPAGE

# --- Exit framework (R = initial risk distance) ---
STOP_ATR_MIN = 1.8           # structural stop clamped into [1.8, 2.6] x ATR
STOP_ATR_MAX = 2.6
STOP_STRUCT_BUFFER_ATR = 0.15  # buffer beyond the swing/zone for the stop
BREAKEVEN_AT_R = 1.0         # legacy (V20.7: the +1R breakeven stop
                             # move was removed; kept only so old
                             # state files / labels still parse)
TP1_AT_R = 1.5               # first partial at +1.5R ...
TP1_FRACTION = 0.20          # ... closing 20% of the initial quantity
TP2_AT_R = 3.0               # second partial at +3.0R ...
TP2_FRACTION = 0.20          # ... closing 20% of the initial quantity
                             # (runner keeps 60% of the initial size)
CHANDELIER_ATR = 3.5         # runner trail: best price -/+ ATR x 3.5
RUNNER_ROOM_R = 0.5          # v20.7: until the profit floor arms, the
                             # post-TP1 trail may not pull the stop
                             # tighter than entry -/+ 0.5R (room for a
                             # full retracement after the first partial)
RUNNER_FLOOR_ARM_R = 2.0     # once MFE >= +2R, the runner stop may not
RUNNER_FLOOR_R = 1.0         # fall below entry +/- 1R (never give back
                             # the whole move)
TIME_STOP_SECONDS = 4 * 3600  # exit if MFE < 0.5R after 4 hours
TIME_STOP_MIN_MFE_R = 0.5
MAX_HOLD_SECONDS = 86400     # 24h base block; extendable (see below)
MAX_HOLD_EXTENSIONS = 2      # up to 2 extra 24h blocks (72h hard cap)
EXTENSION_MIN_R = 1.0        # extension requires unrealized >= +1R and
                             # the HTF bias still aligned with the side

# --- Entry gates ---
MIN_SCORE = 8                # confluence threshold for setups A / B
MIN_SCORE_C = 6              # confluence threshold for setup C (range fade;
                             # half size, and its score mix differs by design)
MIN_ZONE_ROOM_R = 1.5        # required room to opposing zone, in R
F_MIN_ZONE_ROOM_R = 0.5      # V20.22: setup F floor (both directions);
                             # F bypasses the 1.5R gate above, but
                             # zone<0.5 was EV -0.410R (n=25)
COST_FILTER_MULT = 2.0       # risk distance must be >= 2x round-trip cost
# NOTE: with the stop clamped to <= 2.6 x ATR and typical 15m ATR at
# 0.16-0.25% of price, a 3x multiple could mathematically never pass
# (max R ~= 2.2x round-trip cost). 2x caps cost drag at 50% of initial
# risk as a hard ceiling; the staged exits reduce the realized drag
# further.
COST_FILTER_MULT_E = 1.5     # setup E only (V20.6): E's expected move
# is the vetted-trader consensus itself, not the 15m structural stop
# distance the shared filter measures, so E gets a lower multiple.
# Still caps cost drag at ~67% of initial risk. All other setups
# (A/B/C/D/F) keep COST_FILTER_MULT so their measurement series stay
# comparable.
SETUP_C_RISK_MULT = 0.5      # range fades take half risk

# --- Setup F (V20.4): trend continuation / momentum ----------------
F_BREAK_BARS = 12            # prior bars for the momentum-break extreme
F_RSI_LONG_MIN = 35.0        # continuation band: avoid chasing climaxes
F_RSI_LONG_MAX = 85.0        #   and avoid entering a dead bounce
F_RSI_SHORT_MIN = 15.0       # a waterfall trend prints very low RSI;
F_RSI_SHORT_MAX = 65.0       #   the structural stop carries the risk
F_MAX_EMA21_DIST_ATR = 4.0   # anti-chase: only blocks absurd extensions
F_MAX_BAR_ATR = 2.5          # skip single-bar blow-off entries
F_HV_MIN_ADX = 30.0          # HIGH_VOLATILITY regime needs a stronger
                             # trend proof (full TF alignment + ADX)

# --- Regime thresholds ---
ADX_TREND = 25.0
ADX_RANGE = 20.0
ATR_PCT_HIGH_VOL = 90.0      # ATR percentile >= 90 -> HIGH_VOLATILITY

# --- Risk management ---
DD_THROTTLE_1 = 10.0         # DD >= 10% -> risk x 0.5
DD_THROTTLE_2 = 20.0         # DD >= 20% -> risk x 0.25, setup A only
                             # (V20.4: setup D copy entries are exempt
                             # from the setup veto and still run at the
                             # x0.25 throttled risk; only the DD >= 30%
                             # hard pause stops them)
DD_HARD_PAUSE = 30.0         # DD >= 30% -> 6h circuit breaker
DRAWDOWN_PAUSE_SECONDS = 21600
DAILY_LOSS_LIMIT = 0.10      # daily loss lock at -10%
PAPER_NEVER_STOP = True      # V20.8: paper-only engine. Every entry-
                             # halting lock (DD hard pause, daily loss /
                             # stop locks, consecutive-loss cooldown,
                             # setup vetoes) becomes an alert event
                             # instead of a halt, so verification never
                             # stops. Set False to restore halts (live).
DAILY_STOP_LIMIT = 2         # or after 2 losing stop-outs in a day
MAX_CONSECUTIVE_LOSSES = 3   # 3 losses -> 2h cooldown + next risk halved
CONSECUTIVE_PAUSE_SECONDS = 7200
COOLDOWN_SECONDS = 300

HTTP_TIMEOUT = 30
HISTORY_LIMIT = 1000
TRADE_LIMIT = 1000

CANDLES_15M = 500
CANDLES_1H = 300
CANDLES_4H = 200
CANDLES_1D = 100

# --- V22.0 OMEGA Engine (4h Donchian-55 + 1d Macro + Cross-Asset + Dual Trail) ---
# Evolved from V21.0 APEX after 2.3y / 7m / 52d / 2.0x-cost / 10k-bootstrap
# frontier validation under owner-fixed 40x and 25-50% margin rules.
# Set APEX_ENABLED = False to revert live house entries to legacy A/B/C/F/E/D.
APEX_ENABLED = True
APEX_LIVE_SETUPS = ("H",)
APEX_CHANNEL = 55                # 4h Donchian breakout lookback (prior bars)
APEX_ATR_SMA = 50                # 4h ATR(14) expansion baseline
APEX_ER_PERIOD = 10              # 4h Kaufman Efficiency Ratio window
APEX_ER_MIN = 0.30               # minimum directional efficiency (rejects chop)
APEX_MACRO_EMA_FAST = 20         # 1d macro trend fast EMA
APEX_MACRO_EMA_SLOW = 50         # 1d macro trend slow EMA
APEX_MACRO_BAND = 0.001          # 0.1% hysteresis band around 1d EMA cross
APEX_FUNDING_MAX = 0.0003        # hourly funding crowding cap (0.03%/h)
APEX_STOP_ATR = 1.5              # structural initial stop multiple of 4h ATR
APEX_SL_HARD_CAP_PCT = 0.0160    # 1.60% hard stop cap (bounds 40x/25% loss)
APEX_SL_MAX_RAW_PCT = 0.0350     # skip abnormal volatility spikes > 3.50%
APEX_EARLY_INVAL_4H_BARS = 4     # close back inside breakout level within 16h
APEX_EARLY_INVAL_MAX_MFE_R = 1.0 # only active before trade reaches +1.0R
APEX_BE_AT_R = 1.8               # V22.0: lock BE + RT cost at MFE >= 1.8R
APEX_CLOSE_FLOOR_ARM_R = 3.0     # V22.0: arm profit floor on 4h close >= +3.0R
APEX_CLOSE_FLOOR_LOCK_R = 1.0    # V22.0: lock stop at >= entry +/- 1.0R
APEX_TRAIL_ARM_R = 0.5           # arm dual trail once MFE >= 0.5R
APEX_EXIT_DONCHIAN = 20          # 4h 20-bar Donchian trailing stop
APEX_EXIT_CHANDELIER_ATR = 3.6   # V22.0: 4h best -/+ 3.6 x ATR Chandelier trail
APEX_MAX_HOLD_4H_BARS = 120      # 20-day max hold to capture full fat-tail waves
# V22.0 Cross-Asset Market Breadth (Hyperliquid public 4h candles, fail-open):
# requires at least 1 of ETH/SOL to have 4h EMA(20)/EMA(50) aligned with BTC.
APEX_CROSS_ASSET_ENABLED = True
APEX_CROSS_COINS = ("ETH", "SOL")
APEX_CROSS_CANDLES_4H = 80
APEX_CROSS_EMA_FAST = 20
APEX_CROSS_EMA_SLOW = 50
# V22.0 Volatility-Targeted Sizing inside owner's fixed [25%, 50%] margin band:
# targets Kelly-optimal 18% effective risk when DD < 15%, clamped to [25%, 50%];
# drops back to the 25% floor whenever DD >= 15% (anti-martingale).
APEX_VOL_TARGET_RISK_PCT = 0.18
APEX_VOL_TARGET_DD_THRESHOLD = 15.0

# --- Economic calendar / event risk (V20.1) -------------------
# Fail-open by design: an unreachable calendar never halts trading;
# the hard-coded FOMC schedule below still guards FOMC windows.
ECON_CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
ECON_FETCH_INTERVAL_SECONDS = 86400      # refresh at most once per day
ECON_STALE_SECONDS = 3 * 86400           # older than this -> warn only
ECON_EVENT_PRE_MINUTES = 120             # standard high-impact window
ECON_EVENT_POST_MINUTES = 30
FOMC_EVENT_PRE_MINUTES = 180             # FOMC gets a wider window
FOMC_EVENT_POST_MINUTES = 60
ECON_BLOCK_LOG_INTERVAL_SECONDS = 1800   # throttle EVENT_RISK skip logs

# FOMC statement days (the second day of each meeting), taken from the
# Federal Reserve's published meeting calendar
# (federalreserve.gov/monetarypolicy/fomccalendars.htm, checked
# 2026-10-29). Statements are released at 14:00 Eastern Time.
FOMC_STATEMENT_DAYS = [
    (2026, 1, 28), (2026, 3, 18), (2026, 4, 29), (2026, 6, 17),
    (2026, 7, 29), (2026, 9, 16), (2026, 10, 28), (2026, 12, 9),
    (2027, 1, 27), (2027, 3, 17), (2027, 4, 28), (2027, 6, 9),
    (2027, 7, 28), (2027, 9, 15), (2027, 10, 27), (2027, 12, 8),
    (2028, 1, 26),
]

# --- Copy trading (Setup D, V20.3) ----------------------------
# Source traders vetted 2026-10-30 from the Hyperliquid leaderboard
# + per-address fills (copy_research.json / copy_selection.json):
# >=100 closed trades in ~90d, positive realized PnL, swing-style
# holding times (median >= 1h), no martingale blow-up profile.
# To replace or drop a trader, edit ONLY this list: state tracking
# for removed addresses is discarded; re-added addresses start fresh.
COPY_TRADERS = [
    {"address": "0x24e370916722584204322fad3c179a7fbde6684b", "label": "HL-684B", "enabled": True},
    {"address": "0xca4336bba924332e7f1a08db0cd91d456d5cd918", "label": "HL-D918", "enabled": True},
    {"address": "0xe6ccc91418221ea04c4dac609b0eaee7f34ef79d", "label": "HL-F79D", "enabled": True},
]
COPY_SIGNAL_MAX_AGE_SECONDS = 1800   # ignore source opens older than 30m
COPY_RECHECK_INTERVAL_SECONDS = 86400  # daily performance re-evaluation
COPY_INACTIVE_DAYS = 30              # no fills for 30d -> auto-disable
COPY_MIN_CLOSES_30D = 30             # re-check needs this many closes
COPY_MIN_WIN_RATE_30D = 0.45         # below this (or PnL<0) -> disable
COPY_FOLLOW_SOURCE_EXIT = True       # close our copy when source exits

# --- Consensus trading (Setup E, V20.4) -------------------------
# Ten-trader pool vetted 2026-10-30 (consensus_selection.json):
# the three Setup D traders plus seven more that passed the same
# anti-blow-up / anti-martingale / BTC-positive screens, with the
# sample-size and holding-time floors relaxed for pool membership
# (>= 40 BTC closes in the covered window, median hold >= 0.5h:
# consensus voting reads position *state* every 15 minutes, so it
# tolerates faster traders than single-trader copying, but sub-
# 30-minute median holds flip state between polls and are noise).
# Edit ONLY this list to change the pool; state tracking for
# removed addresses is discarded automatically.
CONSENSUS_TRADERS = [
    {"address": "0xe6ccc91418221ea04c4dac609b0eaee7f34ef79d", "label": "HL-F79D", "enabled": True},
    {"address": "0x24e370916722584204322fad3c179a7fbde6684b", "label": "HL-684B", "enabled": True},
    {"address": "0xca4336bba924332e7f1a08db0cd91d456d5cd918", "label": "HL-D918", "enabled": True},
    {"address": "0x9c16bc8f1104e4d2f72267eb981fa12de7cc4a6f", "label": "HL-4A6F", "enabled": True},
    {"address": "0x418aa6bf98a2b2bc93779f810330d88cde488888", "label": "HL-8888", "enabled": True},
    {"address": "0xc35bf47aca839e371eb70fc5d16a5b747ad4d8dd", "label": "HL-7ACA", "enabled": True},
    {"address": "0xa8bbbd1f531f5b904f750d02c3b0e338f202c463", "label": "HL-C463", "enabled": True},
    {"address": "0xb0026ca48937bd18c5941c05decab68b0fcced8a", "label": "HL-ED8A", "enabled": True},
    {"address": "0x8738542e8fa99afda8eecc8acdae17b68f532274", "label": "HL-2274", "enabled": True},
    {"address": "0x6bbeaa7c0668557ac6c81b63d4451647db962b76", "label": "HL-2B76", "enabled": True},
]
CONSENSUS_MIN_ACTIVE = 5         # >= 5 pool members must hold BTC
CONSENSUS_ENTRY_RATIO = 0.80     # >= 80% of positioned agree -> enter
CONSENSUS_EXIT_RATIO = 0.50      # held side < 50% of positioned -> exit
CONSENSUS_MIN_POOL = 7           # enabled pool below this -> E halted
CONSENSUS_MIN_FETCHED = 5        # fewer successful polls -> reading
                                 # is invalid (no entry, no exit)

# --- Shadow measurement (V20.9): round-4 watchlist ------------------
# Setups G (squeeze breakout, 1h) and H (Donchian-55, 4h) are
# MEASUREMENT ONLY. They never open real positions and never touch
# equity, risk state or daily stats; all of their records live in
# state["shadow"]. The rules below are the round-4 screen
# definitions verbatim (backtest-v4-results.md) -- do not re-tune.
SHADOW_ENABLED = True
SHADOW_TP_R = 1.5            # reference exit: single full TP at +1.5R
SHADOW_HORIZON_BARS_G = 168  # 7 days of 1h bars (screen horizon)
SHADOW_HORIZON_BARS_H = 42   # 7 days of 4h bars (screen horizon)
SHADOW_LEDGER_LIMIT = 500    # completed shadow trades kept in state
# G: previous bar's Bollinger(20, 2.0) width at a low vs the 100
# width values before it, then this bar closes outside the band.
SHADOW_G_BB_PERIOD = 20
SHADOW_G_BB_DEV = 2.0
SHADOW_G_SQUEEZE_LOOKBACK = 100
SHADOW_G_STOP_ATR = 1.5      # initial stop = 1.5 x ATR(14)
# H: close beyond the prior 55 bars' high/low with ATR(14) above
# its trailing 50-bar mean (volatility-expansion confirmation).
SHADOW_H_CHANNEL = 55
SHADOW_H_ATR_SMA = 50
SHADOW_H_STOP_ATR = 1.5      # initial stop = 1.5 x ATR(14)
# --- Shadow measurement (V20.10): setup I, early long ---------------
# LONG only, evaluated once per main (15m) cycle from the live
# context snapshot (see _shadow_signal_i): htf_bias UP, 1h and 15m
# trends UP, structure bias NOT yet UP, relative volume >= 1.2 and
# price above VWAP. Same isolation / reference exit as G / H; the
# definition is fixed -- do not re-tune. Judged at >= 40 forward
# shadow trades by the +1.5R first-hit rate vs the 40.0% fair line.
SHADOW_HORIZON_BARS_I = 672  # 7 days of 15m bars (screen horizon)
SHADOW_I_STOP_ATR = 1.5      # initial stop = 1.5 x ATR(14) (15m)
SHADOW_I_MIN_RELVOL = 1.2    # relative volume entry threshold
# --- Shadow measurement (V20.13): setup J, reclaim long -------------
# LONG only, 15m bars, per-bar signal series (see
# _shadow_signals_j): a confirmed fractal swing low (k=3, as in
# market_structure) is undercut (a bar's low trades below it,
# first break after confirmation, price above the level into
# the break), every close since stays <= the level, and a bar
# closes back above it within SHADOW_J_RECLAIM_BARS bars with
# volume >= SHADOW_J_MIN_RELVOL x the mean of the prior
# SHADOW_J_VOL_PERIOD bars. Same isolation / reference exit as
# G / H / I; the definition is fixed -- do not re-tune. Judged
# at >= 40 forward shadow trades by the +1.5R first-hit rate
# vs the 40.0% fair line.
SHADOW_HORIZON_BARS_J = 672  # 7 days of 15m bars (screen horizon)
SHADOW_J_STOP_ATR = 1.5      # initial stop = 1.5 x ATR(14) (15m)
SHADOW_J_SWING_K = 3         # fractal swing confirmation bars
SHADOW_J_RECLAIM_BARS = 8    # reclaim within 8 bars (2h) of undercut
SHADOW_J_MIN_RELVOL = 1.5    # reclaim-bar relative volume threshold
SHADOW_J_VOL_PERIOD = 20     # relative volume baseline window
# --- Shadow measurement (V20.14): setup K, reclaim short -----------
# SHORT only, 15m bars, per-bar signal series (see
# _shadow_signals_k): the exact mirror of setup J. A confirmed
# fractal swing high (k=3, as in market_structure) is broken to
# the upside (a bar's high trades above it, first break after
# confirmation, price below the level into the break), every
# close since stays >= the level, and a bar closes back below
# it within SHADOW_K_RECLAIM_BARS bars with volume >=
# SHADOW_K_MIN_RELVOL x the mean of the prior
# SHADOW_K_VOL_PERIOD bars (a failed breakout / bull trap).
# Same isolation / reference exit as G / H / I / J; the
# definition is fixed -- do not re-tune. Judged at >= 40
# forward shadow trades by the +1.5R first-hit rate vs the
# 40.0% fair line.
SHADOW_HORIZON_BARS_K = 672  # 7 days of 15m bars (screen horizon)
SHADOW_K_STOP_ATR = 1.5      # initial stop = 1.5 x ATR(14) (15m)
SHADOW_K_SWING_K = 3         # fractal swing confirmation bars
SHADOW_K_RECLAIM_BARS = 8    # rejection within 8 bars (2h) of breakout
SHADOW_K_MIN_RELVOL = 1.5    # rejection-bar relative volume threshold
SHADOW_K_VOL_PERIOD = 20     # relative volume baseline window

# V20.15 (2026-11-20, measurement only -- no trading-logic change):
# shadow setups L (live-F replica, TREND_DOWN shorts) and M (L plus
# the pre-registered exhaustion filter below), the real-risk monitor
# (sizing provenance + risk-cap shadow ledger), the A/B/C entry
# funnel and the Stage 0 window split. The filter thresholds are
# pre-registered general levels; they must NOT be tuned on the
# forward sample (change them only by restarting M as a new setup).
SHADOW_HORIZON_BARS_L = 672  # 7 days of 15m bars (as I / J / K)
SHADOW_HORIZON_BARS_M = 672  # 7 days of 15m bars
SHADOW_M_EMA21_DIST_ATR = 3.0    # |price - EMA21| >= 3.0 ATR -> skip
SHADOW_M_RSI_MAX = 25.0          # RSI <= 25 -> skip
SHADOW_M_BEAR_RUN = 5            # >= 5 consecutive bearish bars -> skip
SHADOW_M_LOW_DIST_ATR = 0.3      # price within 0.3 ATR of 12-bar low
SHADOW_M_LOWER_WICK_RATIO = 0.4  # last-bar lower wick >= 40% of range

RISK_SHADOW_CAPS_PCT = (2.5, 3.0)  # candidate real-risk caps (shadow)
RISK_SHADOW_ENTRIES_LIMIT = 200    # detail rows kept in risk_shadow

ENTRY_FUNNEL_TOP_REASONS_LIMIT = 200  # distinct raw reason keys kept
ENTRY_FUNNEL_DAILY_DAYS = 35          # daily funnel snapshots kept

# Stage 0 window W2 starts only when the owner approves a main-bot
# change (or names a start date): set this to an ISO date string in
# that change. None = W2 not started (W1 stays the live window).
STAGE0_W2_STARTED_AT = "2027-01-01"

# Season 4 balance reset (owner decision 2027-01-01: V21.0 APEX launch
# with $1,000.00 fresh start). Applied idempotently once in load_state()
# when loaded state has season < SEASON_TARGET so merging never conflicts
# with 15-minute Actions state commits.
SEASON_TARGET = 4
SEASON_RESET_EQUITY = 1000.0

# ============================================================
# UTILITIES
# ============================================================

def now_ts():
    return int(time.time())


def iso_now():
    return datetime.now(timezone.utc).isoformat()


def iso_of(ts_seconds):
    return datetime.fromtimestamp(
        int(ts_seconds), tz=timezone.utc
    ).isoformat()


def utc_date():
    return datetime.now(timezone.utc).date().isoformat()


def date_of(ts_seconds):
    return datetime.fromtimestamp(
        int(ts_seconds), tz=timezone.utc
    ).date().isoformat()


def f(v, default=0.0):
    try:
        x = float(v)
        return x if math.isfinite(x) else float(default)
    except (TypeError, ValueError, OverflowError):
        return float(default)


def i(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError, OverflowError):
        return default


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)
    tmp.replace(path)


def read_json(path, default):
    try:
        with path.open(encoding="utf-8") as src:
            return json.load(src)
    except (OSError, json.JSONDecodeError):
        return default


def post(payload):
    req = urllib.request.Request(
        API,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "BTC-Paper-Engine-V20/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as res:
        return json.loads(res.read().decode("utf-8"))


def event(s, kind, **extra):
    s.setdefault("events", []).append({
        "timestamp": iso_now(),
        "type": kind,
        **extra,
    })
    s["events"] = s["events"][-200:]


# ============================================================
# STATE
# ============================================================

def default_state():
    return {
        "build": BUILD,
        "season": SEASON_TARGET,
        "initial_equity": INITIAL_EQUITY,
        "equity": INITIAL_EQUITY,
        "peak_equity": INITIAL_EQUITY,
        "max_drawdown_pct": 0.0,
        "realized_pnl": 0.0,
        "trades": [],
        "equity_history": [],
        "position": None,
        "last_close_ts": 0,
        "last_entry_candle": 0,
        "last_apex_4h_candle": 0,
        "consecutive_losses": 0,
        "consecutive_lock_until": 0,
        "daily_date": utc_date(),
        "daily_start_equity": INITIAL_EQUITY,
        "daily_loss_lock": False,
        "daily_stop_count": 0,
        "next_risk_multiplier": 1.0,
        "drawdown_pause_until": 0,
        "stats_by_setup": {},
        "stats_by_regime": {},
        "last_error": None,
        "events": [],
        "econ_calendar": {
            "fetched_ts": 0,
            "events": [],
            "last_error": None,
            "last_stale_warn_date": "",
            "last_block_key": "",
            "last_block_log_ts": 0,
        },
        "copy": {
            "last_recheck_ts": 0,
            "traders": {},
        },
        "consensus": {
            "last_recheck_ts": 0,
            "traders": {},
            "current": None,
        },
        "shadow": _new_shadow_state(),
        "risk_shadow": None,
        "entry_funnel": None,
        "stage0": None,
    }


def _empty_stats_bucket():
    return {
        "round_trips": 0,
        "wins": 0,
        "losses": 0,
        "net_pnl": 0.0,
        "gross_win": 0.0,
        "gross_loss": 0.0,
        "total_r": 0.0,
        "fees": 0.0,
        "funding_pnl": 0.0,
    }


def _update_stats(bucket_map, key, pos, total_net, total_r):
    bucket = bucket_map.setdefault(key or "UNKNOWN", _empty_stats_bucket())
    bucket["round_trips"] += 1
    if total_net > 0:
        bucket["wins"] += 1
        bucket["gross_win"] += total_net
    elif total_net < 0:
        bucket["losses"] += 1
        bucket["gross_loss"] += total_net
    bucket["net_pnl"] += total_net
    bucket["total_r"] += total_r
    bucket["fees"] += f(pos.get("acc_fees"))
    bucket["funding_pnl"] += f(pos.get("acc_funding"))


def normalize_position(p):
    """Fill V20 fields on a position dict (incl. legacy V19 positions).

    Never moves an existing stop. Legacy positions keep their original
    stop and risk distance; they are managed under the V20 exit
    framework (breakeven / staged partials / chandelier) which can only
    tighten the stop, never loosen it.
    """
    entry = f(p.get("entry_price"))
    distance = max(f(p.get("risk_distance")), 0.01)
    side = p.get("side")

    p.setdefault("entry_fee", 0.0)
    p.setdefault("funding_pnl", 0.0)
    p.setdefault("best_price", entry)
    p.setdefault("worst_price", entry)
    p.setdefault("last_funding_ts", now_ts())
    p.setdefault("last_checked_candle_ts", 0)
    p.setdefault("opened_timestamp", now_ts())
    p.setdefault("leverage", LEVERAGE)
    p.setdefault("origin_build", p.get("build", "LEGACY"))
    p.setdefault("setup", "LEGACY")
    p.setdefault("regime", "UNKNOWN")
    p.setdefault("score_breakdown", {})
    p.setdefault("score", p.get("entry_signal_score"))
    p.setdefault("qty_initial", f(p.get("quantity")))
    p.setdefault("risk_usd_initial", f(p.get("planned_risk")))
    if f(p.get("risk_usd_initial")) <= 0:
        p["risk_usd_initial"] = f(p.get("quantity")) * (
            distance + entry * ROUND_TRIP_COST_RATE
        )
    if side in ("LONG", "SHORT"):
        sign = 1.0 if side == "LONG" else -1.0
        targets = p.get("targets") or {}
        targets.setdefault(
            "tp1_price", entry + sign * distance * TP1_AT_R
        )
        targets.setdefault(
            "tp2_price", entry + sign * distance * TP2_AT_R
        )
        targets.setdefault(
            "be_price",
            entry + sign * entry * ROUND_TRIP_COST_RATE,
        )
        p["targets"] = targets
    p.setdefault("tp1_taken", bool(p.get("partial_taken")))
    p.setdefault("tp2_taken", False)
    p.setdefault("hold_extensions", 0)
    p.setdefault("trend_flip_exit", False)
    p.setdefault("runner_floor_active", False)
    # V20.2: targets for partials that have not fired yet are moved to
    # the current (later / thinner) profile. This only delays profit
    # taking; stops are never touched here.
    if side in ("LONG", "SHORT"):
        sign = 1.0 if side == "LONG" else -1.0
        targets = p.get("targets") or {}
        if not p.get("tp1_taken"):
            targets["tp1_price"] = entry + sign * distance * TP1_AT_R
        if not p.get("tp2_taken"):
            targets["tp2_price"] = entry + sign * distance * TP2_AT_R
        p["targets"] = targets
    p.setdefault("partial_taken", bool(p.get("tp1_taken")))
    p.setdefault("be_moved", False)
    p.setdefault("trail_active", False)
    # Seed MFE from the legacy best-price excursion when available.
    if "mfe_r" not in p and side in ("LONG", "SHORT"):
        best = f(p.get("best_price"), entry)
        favorable = (best - entry) if side == "LONG" else (entry - best)
        p["mfe_r"] = max(0.0, favorable / distance)
    p.setdefault("mfe_r", 0.0)
    p.setdefault("mae_r", 0.0)
    p.setdefault("entry_event_within_24h", None)
    p.setdefault("entry_event_upcoming_24h", None)
    p.setdefault("entry_event_name", None)
    p.setdefault("event_spanned", False)
    p.setdefault("event_spanned_names", [])
    p.setdefault("source_trader", None)
    p.setdefault("source_trader_label", None)
    p.setdefault("source_entry_price", None)
    p.setdefault("copy_source_event_ts", None)
    p.setdefault("copy_detection_lag_seconds", None)
    p.setdefault("consensus_ratio", None)
    p.setdefault("consensus_long_count", None)
    p.setdefault("consensus_short_count", None)
    p.setdefault("consensus_flat_count", None)
    p.setdefault("consensus_members", None)
    p.setdefault("acc_net_pnl", 0.0)
    p.setdefault("acc_fees", f(p.get("entry_fee")))
    p.setdefault("acc_funding", 0.0)
    p.setdefault("saw_stop_loss", False)
    p.setdefault("breakout_level", None)
    p.setdefault("last_managed_4h_ts", 0)
    p.setdefault("bars_4h", 0)
    p.setdefault("close_mfe_r", 0.0)
    return p


def load_state():
    old = read_json(STATE_FILE, {})

    if not isinstance(old, dict) or not old:
        return default_state()

    s = default_state()

    for key, value in old.items():
        s[key] = value

    s["initial_equity"] = f(
        s.get("initial_equity"), INITIAL_EQUITY
    )
    s["equity"] = f(s.get("equity"), s["initial_equity"])
    s["peak_equity"] = max(
        f(s.get("peak_equity"), s["equity"]),
        s["equity"],
    )
    s["max_drawdown_pct"] = max(
        0.0, f(s.get("max_drawdown_pct"))
    )
    s["realized_pnl"] = f(s.get("realized_pnl"))

    if not isinstance(s.get("trades"), list):
        s["trades"] = old.get("paper_trades", [])
    if not isinstance(s.get("trades"), list):
        s["trades"] = []

    if not isinstance(s.get("equity_history"), list):
        s["equity_history"] = []

    if not isinstance(s.get("events"), list):
        s["events"] = []

    if not isinstance(s.get("stats_by_setup"), dict):
        s["stats_by_setup"] = {}
    if not isinstance(s.get("stats_by_regime"), dict):
        s["stats_by_regime"] = {}

    if not isinstance(s.get("econ_calendar"), dict):
        s["econ_calendar"] = {
            "fetched_ts": 0,
            "events": [],
            "last_error": None,
            "last_stale_warn_date": "",
            "last_block_key": "",
            "last_block_log_ts": 0,
        }
    else:
        _cal = s["econ_calendar"]
        if not isinstance(_cal.get("events"), list):
            _cal["events"] = []
        _cal["fetched_ts"] = max(0, i(_cal.get("fetched_ts")))

    if not isinstance(s.get("copy"), dict):
        s["copy"] = {"last_recheck_ts": 0, "traders": {}}
    else:
        if not isinstance(s["copy"].get("traders"), dict):
            s["copy"]["traders"] = {}
        s["copy"]["last_recheck_ts"] = max(
            0, i(s["copy"].get("last_recheck_ts"))
        )

    if not isinstance(s.get("consensus"), dict):
        s["consensus"] = {
            "last_recheck_ts": 0, "traders": {}, "current": None,
        }
    else:
        if not isinstance(s["consensus"].get("traders"), dict):
            s["consensus"]["traders"] = {}
        if "current" not in s["consensus"]:
            s["consensus"]["current"] = None
        s["consensus"]["last_recheck_ts"] = max(
            0, i(s["consensus"].get("last_recheck_ts"))
        )

    if not isinstance(s.get("shadow"), dict):
        s["shadow"] = _new_shadow_state()
    else:
        _sh = s["shadow"]
        _fresh = _new_shadow_state()
        for _k, _v in _fresh.items():
            if _k not in _sh:
                _sh[_k] = _v
        if not isinstance(_sh.get("positions"), dict):
            _sh["positions"] = {"G": None, "H": None, "I": None,
                                "J": None, "K": None}
        for _setup in ("G", "H", "I", "J", "K"):
            if _setup not in _sh["positions"]:
                _sh["positions"][_setup] = None
            if not isinstance(
                (_sh.get("stats") or {}).get(_setup), dict
            ):
                _sh.setdefault("stats", {})[_setup] = (
                    _empty_shadow_stats()
                )
        if not isinstance(_sh.get("ledger"), list):
            _sh["ledger"] = []
        if not isinstance(_sh.get("ghosts"), list):
            _sh["ghosts"] = []
        if not isinstance(_sh.get("last_bar_t"), dict):
            _sh["last_bar_t"] = {"G": 0, "H": 0, "I": 0, "J": 0, "K": 0}
        for _setup in ("G", "H", "I", "J", "K"):
            if _setup not in _sh["last_bar_t"]:
                _sh["last_bar_t"][_setup] = 0

    pos = s.get("position") or s.get("open_position")
    s["position"] = pos if isinstance(pos, dict) else None

    for key in (
        "last_close_ts",
        "last_entry_candle",
        "consecutive_lock_until",
        "drawdown_pause_until",
    ):
        s[key] = max(0, i(s.get(key)))

    s["consecutive_losses"] = max(
        0, i(s.get("consecutive_losses"))
    )
    s["daily_start_equity"] = f(
        s.get("daily_start_equity"), s["equity"]
    )
    s["daily_loss_lock"] = bool(s.get("daily_loss_lock"))
    s["daily_stop_count"] = max(0, i(s.get("daily_stop_count")))
    s["next_risk_multiplier"] = clamp(
        f(s.get("next_risk_multiplier"), 1.0), 0.1, 1.0
    )

    # Convert old permanent drawdown lock to a timed pause.
    if old.get("drawdown_lock") and not s["drawdown_pause_until"]:
        s["drawdown_pause_until"] = (
            now_ts() + DRAWDOWN_PAUSE_SECONDS
        )
        event(
            s,
            "LEGACY_DRAWDOWN_LOCK_MIGRATED",
            pause_seconds=DRAWDOWN_PAUSE_SECONDS,
        )

    if s["position"]:
        s["position"] = normalize_position(s["position"])

    if i(old.get("season")) < SEASON_TARGET:
        prev_season = i(old.get("season"))
        prev_equity = f(s.get("equity"), SEASON_RESET_EQUITY)
        prev_peak = f(s.get("peak_equity"), prev_equity)
        prev_realized = f(s.get("realized_pnl"))
        prev_dd = f(s.get("max_drawdown_pct"))

        s["initial_equity"] = SEASON_RESET_EQUITY
        s["equity"] = SEASON_RESET_EQUITY
        s["peak_equity"] = SEASON_RESET_EQUITY
        s["daily_start_equity"] = SEASON_RESET_EQUITY
        s["realized_pnl"] = 0.0
        s["max_drawdown_pct"] = 0.0
        s["daily_loss_lock"] = False
        s["daily_stop_count"] = 0
        s["consecutive_losses"] = 0
        s["consecutive_lock_until"] = 0
        s["drawdown_pause_until"] = 0
        s["next_risk_multiplier"] = 1.0
        s["dd_limit_alerted"] = False
        s["daily_loss_alerted"] = False
        s["daily_stop_alerted"] = False
        s["season"] = SEASON_TARGET
        s["season_started_at"] = iso_now()
        s["season_note"] = (
            "Season 4 Start: V21.0 APEX (4h Donchian-55 + 1d macro) + "
            "$1,000.00 reset (owner decision 2027-01-01)"
        )
        s["previous_season_archive"] = "archive/season3_state.json"
        event(
            s,
            "SEASON_RESET",
            from_season=prev_season,
            to_season=SEASON_TARGET,
            prev_equity=round(prev_equity, 4),
            prev_peak_equity=round(prev_peak, 4),
            prev_realized_pnl=round(prev_realized, 4),
            prev_max_drawdown_pct=round(prev_dd, 4),
            new_equity=SEASON_RESET_EQUITY,
        )

    s["build"] = BUILD
    return s


# ============================================================
# ECONOMIC CALENDAR (event-risk filter, V20.1)
# ============================================================

def _eastern_dst_bounds_utc(year):
    """US Eastern DST window in UTC (2nd Sun Mar 07:00Z .. 1st Sun Nov 06:00Z)."""
    def nth_sunday(month, n):
        d = datetime(year, month, 1, tzinfo=timezone.utc)
        delta = (6 - d.weekday()) % 7  # days until the first Sunday
        return d + timedelta(days=delta + 7 * (n - 1))
    return (nth_sunday(3, 2).replace(hour=7),
            nth_sunday(11, 1).replace(hour=6))


def eastern_to_utc_ts(year, month, day, hour=14, minute=0):
    """Epoch seconds for a US Eastern wall-clock time (DST aware)."""
    naive = datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
    start, end = _eastern_dst_bounds_utc(year)
    as_edt = naive + timedelta(hours=4)
    offset = 4 if start <= as_edt < end else 5
    return int((naive + timedelta(hours=offset)).timestamp())


def fomc_fallback_events():
    """FOMC statement events from the hard-coded official schedule."""
    return [{
        "title": "FOMC: Federal Funds Rate / Statement (official schedule)",
        "category": "FOMC",
        "ts": eastern_to_utc_ts(y, m, d, 14, 0),
        "impact": "High",
        "source": "fomc_fallback",
    } for (y, m, d) in FOMC_STATEMENT_DAYS]


def classify_econ_event(title, country, impact):
    """Map a calendar item to an event category, or None if not targeted.

    Only USD events flagged High impact are targeted. Named categories
    cover the releases that routinely move BTC; any other USD High item
    falls into OTHER_HIGH and is gated with the standard window.
    """
    if (country or "").upper() != "USD":
        return None
    if (impact or "").strip().lower() != "high":
        return None
    t = (title or "").lower()
    if "fomc" in t or "federal funds" in t or "fed chair" in t:
        return "FOMC"
    if "claims" in t:
        return "CLAIMS"
    if ("nonfarm" in t or "non-farm" in t or "unemployment rate" in t
            or "average hourly earnings" in t):
        return "EMPLOYMENT"
    if "cpi" in t or "consumer price" in t:
        return "CPI"
    if "pce" in t:
        return "PCE"
    if "ppi" in t or "producer price" in t:
        return "PPI"
    if "retail sales" in t:
        return "RETAIL"
    if "gdp" in t or "gross domestic" in t:
        return "GDP"
    if "ism" in t:
        return "ISM"
    return "OTHER_HIGH"


def fetch_econ_calendar():
    """Fetch this week's calendar feed and return targeted USD events."""
    req = urllib.request.Request(
        ECON_CALENDAR_URL,
        headers={"User-Agent": "Mozilla/5.0 (compatible; btc-paper-engine)"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    events = []
    if not isinstance(payload, list):
        return events
    for item in payload:
        if not isinstance(item, dict):
            continue
        category = classify_econ_event(
            item.get("title"), item.get("country"), item.get("impact")
        )
        if not category:
            continue
        try:
            ts = int(datetime.fromisoformat(item.get("date")).timestamp())
        except Exception:
            continue
        events.append({
            "title": item.get("title"),
            "category": category,
            "ts": ts,
            "impact": "High",
            "source": "feed",
        })
    return events


def refresh_econ_calendar(s, now_s=None):
    """Refresh the cached calendar at most once per day (fail-open)."""
    now = int(now_s) if now_s is not None else now_ts()
    cal = s.get("econ_calendar")
    if not isinstance(cal, dict):
        cal = {
            "fetched_ts": 0, "events": [], "last_error": None,
            "last_stale_warn_date": "", "last_block_key": "",
            "last_block_log_ts": 0,
        }
        s["econ_calendar"] = cal
    if now - i(cal.get("fetched_ts")) >= ECON_FETCH_INTERVAL_SECONDS:
        try:
            fresh = fetch_econ_calendar()
            merged = {}
            for e in cal.get("events", []):
                if isinstance(e, dict):
                    merged[(e.get("title"), i(e.get("ts")))] = e
            for e in fresh:
                merged[(e["title"], e["ts"])] = e
            cal["events"] = sorted(
                merged.values(), key=lambda e: i(e.get("ts"))
            )
            cal["fetched_ts"] = now
            cal["last_error"] = None
            event(s, "ECON_CALENDAR_UPDATED", events=len(fresh))
        except Exception as exc:
            cal["last_error"] = f"{type(exc).__name__}: {exc}"
            event(s, "ECON_CALENDAR_FETCH_FAILED", error=cal["last_error"])
    # Keep a rolling window: 3 days back .. 40 days ahead.
    lo, hi = now - 3 * 86400, now + 40 * 86400
    cal["events"] = [
        e for e in cal.get("events", [])
        if isinstance(e, dict) and lo <= i(e.get("ts")) <= hi
    ][-300:]
    fetched = i(cal.get("fetched_ts"))
    if (fetched == 0 or now - fetched > ECON_STALE_SECONDS) \
            and cal.get("last_stale_warn_date") != utc_date():
        cal["last_stale_warn_date"] = utc_date()
        event(
            s, "ECON_CALENDAR_STALE", fetched_ts=fetched,
            note="calendar unknown; fail-open, FOMC fallback still active",
        )
    return cal


def current_econ_events(s):
    """Feed events plus FOMC fallback days not covered by the feed."""
    cal = s.get("econ_calendar") or {}
    feed_events = [
        e for e in cal.get("events", []) if isinstance(e, dict)
    ]
    feed_fomc_ts = [
        i(e.get("ts")) for e in feed_events if e.get("category") == "FOMC"
    ]
    out = list(feed_events)
    for fb in fomc_fallback_events():
        if any(abs(fb["ts"] - ts) <= 12 * 3600 for ts in feed_fomc_ts):
            continue  # the feed already covers this meeting
        out.append(fb)
    out.sort(key=lambda e: i(e.get("ts")))
    return out


def _event_window(e):
    ts = i(e.get("ts"))
    if e.get("category") == "FOMC":
        return (ts - FOMC_EVENT_PRE_MINUTES * 60,
                ts + FOMC_EVENT_POST_MINUTES * 60)
    return (ts - ECON_EVENT_PRE_MINUTES * 60,
            ts + ECON_EVENT_POST_MINUTES * 60)


def event_window_status(s, now_s=None):
    """Is `now` inside a high-impact event window? What is next?"""
    now = int(now_s) if now_s is not None else now_ts()
    cal = s.get("econ_calendar") or {}
    fetched = i(cal.get("fetched_ts"))
    active = None
    nxt = None
    for e in current_econ_events(s):
        lo, hi = _event_window(e)
        if lo <= now <= hi:
            active = e
        if nxt is None and hi >= now:
            nxt = e
    return {
        "blocked": active is not None,
        "active_event": active,
        "next_event": nxt,
        "calendar_stale": fetched == 0 or now - fetched > ECON_STALE_SECONDS,
    }


def entry_event_fields(s, ts_now):
    """Event-proximity tags stamped onto a position at entry time."""
    fields = {
        "entry_event_within_24h": False,
        "entry_event_upcoming_24h": False,
        "entry_event_name": None,
    }
    past = None
    upcoming = None
    for e in current_econ_events(s):
        ts = i(e.get("ts"))
        if ts <= ts_now and ts_now - ts <= 86400:
            past = e  # events are sorted; the last match is the closest
        if upcoming is None and ts_now < ts <= ts_now + 86400:
            upcoming = e
    if past is not None:
        fields["entry_event_within_24h"] = True
        fields["entry_event_name"] = past.get("title")
    if upcoming is not None:
        fields["entry_event_upcoming_24h"] = True
        if fields["entry_event_name"] is None:
            fields["entry_event_name"] = upcoming.get("title")
    return fields


def update_position_event_span(s, now_s=None):
    """Tag the open position if a high-impact release happened mid-hold."""
    pos = s.get("position")
    if not pos:
        return
    now = int(now_s) if now_s is not None else now_ts()
    opened = i(pos.get("opened_timestamp"))
    names = list(pos.get("event_spanned_names") or [])
    spanned = bool(pos.get("event_spanned"))
    for e in current_econ_events(s):
        ts = i(e.get("ts"))
        if opened < ts <= now and e.get("title") not in names:
            names.append(e.get("title"))
            spanned = True
    pos["event_spanned"] = spanned
    pos["event_spanned_names"] = names


def _next_high_event_payload(s):
    st = event_window_status(s)
    e = st["next_event"]
    if not e:
        return None
    active = st["active_event"]
    return {
        "title": e.get("title"),
        "category": e.get("category"),
        "timestamp": i(e.get("ts")),
        "time": iso_of(i(e.get("ts"))),
        "in_window": bool(
            active and i(active.get("ts")) == i(e.get("ts"))
        ),
    }


def _event_risk_payload(s):
    st = event_window_status(s)
    cal = s.get("econ_calendar") or {}
    active = st["active_event"]
    return {
        "blocked": st["blocked"],
        "active_event": active.get("title") if active else None,
        "active_category": active.get("category") if active else None,
        "calendar_updated_ts": i(cal.get("fetched_ts")),
        "calendar_stale": st["calendar_stale"],
        "calendar_last_error": cal.get("last_error"),
    }


# ============================================================
# MARKET DATA
# ============================================================

def fetch_market():
    """Return dict with price, funding rate and premium (HL asset ctx)."""
    mids = post({"type": "allMids"})
    price = f(mids.get(COIN)) if isinstance(mids, dict) else 0.0

    if price <= 0:
        raise RuntimeError("BTC price unavailable from Hyperliquid")

    funding = 0.0
    premium = 0.0
    open_interest = 0.0

    try:
        result = post({"type": "metaAndAssetCtxs"})

        if isinstance(result, list) and len(result) > 1:
            universe = result[0].get("universe", [])
            contexts = result[1]

            for index, asset in enumerate(universe):
                if asset.get("name") == COIN and index < len(contexts):
                    funding = f(contexts[index].get("funding"))
                    premium = f(contexts[index].get("premium"))
                    open_interest = f(contexts[index].get("openInterest"))
                    break

    except Exception as exc:
        print("Funding/premium unavailable:", exc)

    return {
        "price": price,
        "funding": funding,
        "premium": premium,
        "open_interest": open_interest,
    }


def fetch_price_funding():
    m = fetch_market()
    return m["price"], m["funding"]


_INTERVAL_MINUTES = {"15m": 15, "1h": 60, "4h": 240, "1d": 1440}


def parse_candles(result, interval, limit, now_ms=None):
    """Convert a raw candleSnapshot response to closed-candle dicts."""
    minutes = _INTERVAL_MINUTES[interval]
    end = int(now_ms if now_ms is not None else time.time() * 1000)

    if not isinstance(result, list):
        raise RuntimeError("Invalid candle response: " + interval)

    candles = []

    for item in result:
        candle = {
            "t": i(item.get("t")),
            "T": i(item.get("T")),
            "o": f(item.get("o")),
            "h": f(item.get("h")),
            "l": f(item.get("l")),
            "c": f(item.get("c")),
            "v": f(item.get("v")),
            "n": i(item.get("n")),
        }

        # Exclude an unfinished candle.
        if (
            candle["t"] > 0
            and candle["c"] > 0
            and candle["h"] >= candle["l"] > 0
            and candle["t"] + minutes * 60_000 <= end
        ):
            candles.append(candle)

    candles.sort(key=lambda x: x["t"])
    return candles[-limit:] if limit else candles


def fetch_candles(interval, limit=200, coin=COIN):
    minutes = _INTERVAL_MINUTES[interval]

    end = int(time.time() * 1000)
    start = end - minutes * 60_000 * (limit + 5)

    result = post({
        "type": "candleSnapshot",
        "req": {
            "coin": coin,
            "interval": interval,
            "startTime": start,
            "endTime": end,
        },
    })

    candles = parse_candles(result, interval, limit, end)

    if len(candles) < 35:
        raise RuntimeError(f"Not enough closed candles: {coin} {interval}")

    return candles


def fetch_cross_asset_4h():
    """Fetch closed 4h candles for cross-asset breadth coins (fail-open)."""
    out = {}
    if not APEX_CROSS_ASSET_ENABLED:
        return out
    for coin in APEX_CROSS_COINS:
        try:
            out[coin] = fetch_candles("4h", APEX_CROSS_CANDLES_4H, coin=coin)
        except Exception as exc:
            print(f"Cross-asset 4h unavailable ({coin}):", exc)
    return out


# ============================================================
# INDICATORS
# ============================================================

def ema(values, period):
    if not values:
        return []

    alpha = 2.0 / (period + 1.0)
    result = [values[0]]

    for value in values[1:]:
        result.append(alpha * value + (1 - alpha) * result[-1])

    return result


def rsi(values, period=14):
    if len(values) < period + 1:
        return 50.0

    changes = [
        values[index] - values[index - 1]
        for index in range(1, len(values))
    ]

    gains = [max(x, 0.0) for x in changes]
    losses = [max(-x, 0.0) for x in changes]

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for index in range(period, len(changes)):
        avg_gain = (
            avg_gain * (period - 1) + gains[index]
        ) / period
        avg_loss = (
            avg_loss * (period - 1) + losses[index]
        ) / period

    if avg_loss <= 0:
        return 100.0 if avg_gain > 0 else 50.0

    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def _true_ranges(candles):
    trs = [0.0]
    for index in range(1, len(candles)):
        current = candles[index]
        previous_close = candles[index - 1]["c"]
        trs.append(max(
            current["h"] - current["l"],
            abs(current["h"] - previous_close),
            abs(current["l"] - previous_close),
        ))
    return trs


def atr_series(candles, period=14):
    """Wilder ATR aligned with candles (index 0..period-1 are warmup)."""
    trs = _true_ranges(candles)
    out = [0.0] * len(candles)
    if len(candles) <= period:
        return out

    value = sum(trs[1:period + 1]) / period
    out[period] = value
    for index in range(period + 1, len(candles)):
        value = (value * (period - 1) + trs[index]) / period
        out[index] = value
    return out


def atr(candles, period=14):
    series = atr_series(candles, period)
    value = series[-1] if series else 0.0
    if value <= 0:
        return candles[-1]["c"] * 0.002
    return max(value, 0.01)


def atr_percentile(candles, period=14, lookback=100):
    """Percentile rank (0-100) of the current ATR within recent ATRs."""
    series = [x for x in atr_series(candles, period) if x > 0]
    if len(series) < 20:
        return 50.0
    window = series[-lookback:]
    current = window[-1]
    below = sum(1 for x in window if x < current)
    return below / len(window) * 100.0


def bollinger(values, period=20, deviations=2.0):
    if len(values) < period:
        last = values[-1] if values else 0.0
        return {
            "middle": last,
            "upper": last,
            "lower": last,
            "width_pct": 0.0,
            "position": 0.5,
            "state": "UNKNOWN",
        }

    window = values[-period:]
    middle = sum(window) / period
    variance = sum((x - middle) ** 2 for x in window) / period
    sd = math.sqrt(max(variance, 0.0))

    upper = middle + deviations * sd
    lower = middle - deviations * sd
    width_pct = (
        (upper - lower) / middle * 100.0 if middle else 0.0
    )

    current = values[-1]
    band_range = upper - lower

    position = (
        (current - lower) / band_range
        if band_range > 0 else 0.5
    )

    position = clamp(position, -1.0, 2.0)

    if position >= 1.0:
        state = "ABOVE_UPPER"
    elif position <= 0.0:
        state = "BELOW_LOWER"
    elif position >= 0.8:
        state = "NEAR_UPPER"
    elif position <= 0.2:
        state = "NEAR_LOWER"
    else:
        state = "INSIDE"

    return {
        "middle": middle,
        "upper": upper,
        "lower": lower,
        "width_pct": width_pct,
        "position": position,
        "state": state,
    }


def trend(candles):
    values = [x["c"] for x in candles]
    fast = ema(values, 9)[-1]
    slow = ema(values, 21)[-1]

    if fast > slow * 1.0003:
        return "UP"
    if fast < slow * 0.9997:
        return "DOWN"
    return "SIDEWAYS"


def macd(values, fast=12, slow=26, signal_period=9):
    """Return dict with macd line, signal line and histogram (last bar)."""
    if len(values) < slow + signal_period:
        return {"line": 0.0, "signal": 0.0, "hist": 0.0, "hist_prev": 0.0}

    ema_fast = ema(values, fast)
    ema_slow = ema(values, slow)
    line = [a - b for a, b in zip(ema_fast, ema_slow)]
    signal = ema(line, signal_period)
    hist = line[-1] - signal[-1]
    hist_prev = line[-2] - signal[-2] if len(line) >= 2 else hist

    return {
        "line": line[-1],
        "signal": signal[-1],
        "hist": hist,
        "hist_prev": hist_prev,
    }


def adx(candles, period=14):
    """Wilder ADX. Returns last ADX value (0-100)."""
    n = len(candles)
    if n < 2 * period + 2:
        return 0.0

    trs = []
    plus_dm = []
    minus_dm = []
    for idx in range(1, n):
        cur = candles[idx]
        prev = candles[idx - 1]
        up = cur["h"] - prev["h"]
        down = prev["l"] - cur["l"]
        plus_dm.append(up if (up > down and up > 0) else 0.0)
        minus_dm.append(down if (down > up and down > 0) else 0.0)
        trs.append(max(
            cur["h"] - cur["l"],
            abs(cur["h"] - prev["c"]),
            abs(cur["l"] - prev["c"]),
        ))

    def _wilder_smooth(values):
        out = []
        total = sum(values[:period])
        out.append(total)
        for value in values[period:]:
            total = total - total / period + value
            out.append(total)
        return out

    s_tr = _wilder_smooth(trs)
    s_plus = _wilder_smooth(plus_dm)
    s_minus = _wilder_smooth(minus_dm)

    dxs = []
    for s_t, s_p, s_m in zip(s_tr, s_plus, s_minus):
        if s_t <= 0:
            dxs.append(0.0)
            continue
        plus_di = 100.0 * s_p / s_t
        minus_di = 100.0 * s_m / s_t
        denom = plus_di + minus_di
        dxs.append(
            100.0 * abs(plus_di - minus_di) / denom if denom > 0 else 0.0
        )

    if len(dxs) < period:
        return dxs[-1] if dxs else 0.0

    value = sum(dxs[:period]) / period
    for dx in dxs[period:]:
        value = (value * (period - 1) + dx) / period
    return value


def daily_vwap(candles):
    """Session (UTC day) VWAP from 15m candles, using the last bar's day."""
    if not candles:
        return 0.0
    last_day = date_of(candles[-1]["t"] // 1000)
    num = 0.0
    den = 0.0
    for candle in candles:
        if date_of(candle["t"] // 1000) != last_day:
            continue
        typical = (candle["h"] + candle["l"] + candle["c"]) / 3.0
        num += typical * candle["v"]
        den += candle["v"]
    if den <= 0:
        return candles[-1]["c"]
    return num / den


def relative_volume(candles, period=20):
    """Last bar volume vs the mean of the preceding `period` bars."""
    if len(candles) < period + 1:
        return 1.0
    window = [c["v"] for c in candles[-period - 1:-1]]
    mean_v = sum(window) / len(window) if window else 0.0
    if mean_v <= 0:
        return 1.0
    return candles[-1]["v"] / mean_v


def swing_points(candles, k=3, lookback=160):
    """Confirmed fractal swings: list of {index, kind, price, t}.

    A swing at index j is only included once bars up to j+k exist,
    so no future information leaks into decisions at the last bar.
    """
    start = max(k, len(candles) - lookback)
    out = []
    for j in range(start, len(candles) - k):
        high = candles[j]["h"]
        low = candles[j]["l"]
        is_high = all(
            candles[j + d]["h"] <= high for d in range(-k, k + 1) if d != 0
        ) and any(
            candles[j + d]["h"] < high for d in range(-k, k + 1) if d != 0
        )
        is_low = all(
            candles[j + d]["l"] >= low for d in range(-k, k + 1) if d != 0
        ) and any(
            candles[j + d]["l"] > low for d in range(-k, k + 1) if d != 0
        )
        if is_high:
            out.append({
                "index": j, "kind": "HIGH", "price": high,
                "t": candles[j]["t"],
            })
        if is_low:
            out.append({
                "index": j, "kind": "LOW", "price": low,
                "t": candles[j]["t"],
            })
    return out


def market_structure(candles, price):
    """Swing-based structure bias + nearest support/resistance zones."""
    swings = swing_points(candles)
    highs = [s for s in swings if s["kind"] == "HIGH"]
    lows = [s for s in swings if s["kind"] == "LOW"]

    structure = "MIXED"
    if len(highs) >= 2 and len(lows) >= 2:
        hh = highs[-1]["price"] > highs[-2]["price"]
        hl = lows[-1]["price"] > lows[-2]["price"]
        lh = highs[-1]["price"] < highs[-2]["price"]
        ll = lows[-1]["price"] < lows[-2]["price"]
        if hh and hl:
            structure = "UP"
        elif lh and ll:
            structure = "DOWN"

    # Round numbers on a 1000 USD grid act as psychological zones
    # (a 500 grid would sit inside 1.5R almost permanently at current
    # ATR levels and veto nearly every entry by construction).
    grid = 1000.0
    round_above = (math.floor(price / grid) + 1) * grid
    round_below = math.floor(price / grid) * grid
    if round_below >= price:
        round_below -= grid

    above = [s["price"] for s in highs if s["price"] > price]
    above.append(round_above)
    below = [s["price"] for s in lows if s["price"] < price]
    below.append(round_below)

    resistance = min(above) if above else None
    support = max(below) if below else None

    return {
        "structure": structure,
        "support": support,
        "resistance": resistance,
        "last_swing_high": highs[-1]["price"] if highs else None,
        "last_swing_low": lows[-1]["price"] if lows else None,
        "prev_swing_high": highs[-2]["price"] if len(highs) >= 2 else None,
        "prev_swing_low": lows[-2]["price"] if len(lows) >= 2 else None,
        "recent_swing_highs": [s["price"] for s in highs[-4:]],
        "recent_swing_lows": [s["price"] for s in lows[-4:]],
        "swings": swings[-12:],
    }


# ============================================================
# MARKET CONTEXT: REGIME + STRUCTURE + CONFLUENCE
# ============================================================

def classify_regime(adx_value, atr_pct, htf_bias, structure_bias):
    if atr_pct >= ATR_PCT_HIGH_VOL:
        return "HIGH_VOLATILITY"
    if adx_value >= ADX_TREND:
        direction = structure_bias if structure_bias in ("UP", "DOWN") \
            else htf_bias
        if direction == "UP":
            return "TREND_UP"
        if direction == "DOWN":
            return "TREND_DOWN"
        return "NEUTRAL"
    if adx_value < ADX_RANGE:
        return "RANGE"
    return "NEUTRAL"


def efficiency_ratio(values, period=10):
    """Kaufman Efficiency Ratio in [0, 1] (0=pure chop, 1=clean trend)."""
    if len(values) < period + 1:
        return None
    change = abs(values[-1] - values[-1 - period])
    vol = sum(
        abs(values[k] - values[k - 1])
        for k in range(len(values) - period, len(values))
    )
    if vol <= 0:
        return 0.0
    return change / vol


def macro_trend_1d(c1d):
    """Daily macro trend from closed 1d EMA(20) vs EMA(50) +/- band."""
    if not c1d or len(c1d) < APEX_MACRO_EMA_SLOW:
        return "UNKNOWN", None, None
    closes = [x["c"] for x in c1d]
    e_fast = ema(closes, APEX_MACRO_EMA_FAST)[-1]
    e_slow = ema(closes, APEX_MACRO_EMA_SLOW)[-1]
    if e_fast > e_slow * (1.0 + APEX_MACRO_BAND):
        return "UP", e_fast, e_slow
    if e_fast < e_slow * (1.0 - APEX_MACRO_BAND):
        return "DOWN", e_fast, e_slow
    return "SIDEWAYS", e_fast, e_slow


def _cross_asset_breadth(cross_4h):
    """Evaluate 4h EMA(20) vs EMA(50) direction for ETH/SOL breadth coins.

    Fail-open by design: coins with missing/short history report UNKNOWN.
    Breadth passes for a direction when no breadth coins are available
    (fail-open) OR at least one available coin aligns with the direction.
    """
    dirs = {}
    available = 0
    for coin in APEX_CROSS_COINS:
        bars = (cross_4h or {}).get(coin)
        if not bars or len(bars) < APEX_CROSS_EMA_SLOW:
            dirs[coin] = "UNKNOWN"
            continue
        closes = [x["c"] for x in bars]
        e_fast = ema(closes, APEX_CROSS_EMA_FAST)[-1]
        e_slow = ema(closes, APEX_CROSS_EMA_SLOW)[-1]
        available += 1
        if e_fast > e_slow:
            dirs[coin] = "UP"
        elif e_fast < e_slow:
            dirs[coin] = "DOWN"
        else:
            dirs[coin] = "SIDEWAYS"
    long_ok = (available == 0) or any(v == "UP" for v in dirs.values())
    short_ok = (available == 0) or any(v == "DOWN" for v in dirs.values())
    return {
        "enabled": APEX_CROSS_ASSET_ENABLED,
        "available": available,
        "directions": dirs,
        "long_ok": long_ok,
        "short_ok": short_ok,
    }


def _build_apex_snapshot(c4, c1d, funding, cross_4h=None):
    """Compute strictly-closed 4h/1d/cross-asset OMEGA breakout state."""
    d_trend, d_e20, d_e50 = macro_trend_1d(c1d)
    breadth = _cross_asset_breadth(cross_4h)
    snap = {
        "enabled": APEX_ENABLED,
        "trend_1d": d_trend,
        "ema20_1d": d_e20,
        "ema50_1d": d_e50,
        "candle_4h_ts": c4[-1]["t"] if c4 else 0,
        "close_4h": c4[-1]["c"] if c4 else None,
        "channel_high": None,
        "channel_low": None,
        "atr_4h": None,
        "atr_4h_sma50": None,
        "atr_expanding": False,
        "er10_4h": None,
        "funding": funding,
        "cross_asset": breadth,
        "ready": False,
    }
    if not c4 or len(c4) < max(APEX_CHANNEL + 1, APEX_ATR_SMA + 15):
        return snap
    prior = c4[-(APEX_CHANNEL + 1):-1]
    don_hi = max(c["h"] for c in prior)
    don_lo = min(c["l"] for c in prior)
    atrs4 = atr_series(c4, 14)
    if len(atrs4) < APEX_ATR_SMA:
        return snap
    atr4 = atrs4[-1]
    atr4_sma = sum(atrs4[-APEX_ATR_SMA:]) / APEX_ATR_SMA
    er4 = efficiency_ratio([c["c"] for c in c4], APEX_ER_PERIOD)
    snap.update({
        "channel_high": don_hi,
        "channel_low": don_lo,
        "atr_4h": atr4,
        "atr_4h_sma50": atr4_sma,
        "atr_expanding": bool(atr4 and atr4_sma and atr4 > atr4_sma),
        "er10_4h": er4,
        "ready": True,
    })
    return snap


def build_context(c15, c1, c4, funding, premium=0.0, c1d=None, cross_4h=None):
    values = [x["c"] for x in c15]
    ema9 = ema(values, 9)
    ema21 = ema(values, 21)

    current = values[-1]
    previous = values[-2]

    rv = rsi(values)
    av = atr(c15)
    atr_pct = atr_percentile(c15)
    adx_value = adx(c15)
    mc = macd(values)
    bb = bollinger(values)
    vwap = daily_vwap(c15)
    relvol = relative_volume(c15)

    trends = {
        "15m": trend(c15),
        "1h": trend(c1),
        "4h": trend(c4),
    }

    htf_points = 0
    htf_points += 1 if trends["1h"] == "UP" else (
        -1 if trends["1h"] == "DOWN" else 0
    )
    htf_points += 2 if trends["4h"] == "UP" else (
        -2 if trends["4h"] == "DOWN" else 0
    )
    htf_bias = "UP" if htf_points >= 2 else (
        "DOWN" if htf_points <= -2 else "NEUTRAL"
    )

    structure = market_structure(c15, current)
    regime = classify_regime(
        adx_value, atr_pct, htf_bias, structure["structure"]
    )
    apex_snap = _build_apex_snapshot(c4, c1d, funding, cross_4h=cross_4h)

    # Fibonacci levels from recent 1h candles (dashboard/context only).
    window = c1[-min(80, len(c1)):]
    swing_high = max(x["h"] for x in window)
    swing_low = min(x["l"] for x in window)
    span = swing_high - swing_low
    fib_levels = {
        key: swing_high - span * ratio
        for key, ratio in {
            "0.236": 0.236,
            "0.382": 0.382,
            "0.500": 0.500,
            "0.618": 0.618,
            "0.786": 0.786,
        }.items()
    }

    return {
        "price": current,
        "previous_close": previous,
        "last_candle": c15[-1],
        "prev_candle": c15[-2],
        "candles": c15,
        "candles_4h": c4,
        "candles_1d": c1d,
        "ema9": ema9[-1],
        "ema21": ema21[-1],
        "ema9_prev": ema9[-2],
        "rsi": rv,
        "atr": av,
        "atr_percentile": atr_pct,
        "adx": adx_value,
        "macd": mc,
        "bollinger": bb,
        "vwap": vwap,
        "relative_volume": relvol,
        "trend_15m": trends["15m"],
        "trend_1h": trends["1h"],
        "trend_4h": trends["4h"],
        "trend_1d": apex_snap["trend_1d"],
        "htf_bias": htf_bias,
        "structure": structure,
        "regime": regime,
        "funding": funding,
        "premium": premium,
        "apex": apex_snap,
        "fibonacci": {
            "swing_high": swing_high,
            "swing_low": swing_low,
            "levels": fib_levels,
            "trend": trends["1h"],
        },
    }


def _crowding_points(ctx, side):
    """Funding/premium crowding: fade crowded positioning."""
    points = 0
    funding = ctx["funding"]
    premium = ctx["premium"]
    # Funding is hourly on Hyperliquid; +/-0.03% is clearly crowded.
    if side == "LONG":
        if funding >= 0.0003:
            points -= 2
        elif funding <= -0.0003:
            points += 1
        if premium >= 0.0005:
            points -= 1
        elif premium <= -0.0005:
            points += 1
    else:
        if funding <= -0.0003:
            points -= 2
        elif funding >= 0.0003:
            points += 1
        if premium <= -0.0005:
            points -= 1
        elif premium >= 0.0005:
            points += 1
    return points


def score_breakdown(ctx, side, setup):
    """Confluence scoring for one direction. Returns (total, breakdown)."""
    sign = 1 if side == "LONG" else -1
    bd = {}

    # Higher-timeframe bias.
    pts = 0
    t1 = ctx["trend_1h"]
    t4 = ctx["trend_4h"]
    want = "UP" if side == "LONG" else "DOWN"
    against = "DOWN" if side == "LONG" else "UP"
    if setup != "C":
        if t1 == want:
            pts += 2
        elif t1 == against:
            pts -= 2
        if t4 == want:
            pts += 2
        elif t4 == against:
            pts -= 2
    bd["htf_bias"] = pts

    # Market structure.
    pts = 0
    structure = ctx["structure"]["structure"]
    if setup != "C":
        if structure == want:
            pts += 2
        elif structure == against:
            pts -= 2
    bd["structure"] = pts

    # Momentum: MACD histogram direction + expansion.
    pts = 0
    hist = ctx["macd"]["hist"]
    hist_prev = ctx["macd"]["hist_prev"]
    if sign * hist > 0:
        pts += 1
        if sign * (hist - hist_prev) > 0:
            pts += 1
    elif sign * hist < 0 and sign * (hist - hist_prev) < 0:
        pts -= 1
    bd["macd_momentum"] = pts

    # RSI band / extremes.
    pts = 0
    rv = ctx["rsi"]
    if setup == "C":
        if side == "LONG" and rv <= 32:
            pts += 2
        elif side == "SHORT" and rv >= 68:
            pts += 2
        # A Bollinger-band extreme confirms the mean-reversion edge.
        bb_pos = ctx["bollinger"]["position"]
        if (side == "LONG" and bb_pos <= 0.05) or (
            side == "SHORT" and bb_pos >= 0.95
        ):
            pts += 1
    else:
        if side == "LONG":
            if 40 <= rv <= 70:
                pts += 1
            elif rv > 78:
                pts -= 1
        else:
            if 30 <= rv <= 60:
                pts += 1
            elif rv < 22:
                pts -= 1
    bd["rsi"] = pts

    # Relative volume.
    pts = 0
    if ctx["relative_volume"] >= 1.3:
        pts += 1
    bd["volume"] = pts

    # VWAP position (trend setups only; range fades ignore VWAP).
    pts = 0
    if setup != "C" and ctx["vwap"] > 0:
        if side == "LONG" and ctx["price"] >= ctx["vwap"]:
            pts += 1
        elif side == "SHORT" and ctx["price"] <= ctx["vwap"]:
            pts += 1
    bd["vwap"] = pts

    # Crowding (funding / premium).
    bd["crowding"] = _crowding_points(ctx, side)

    # Volatility fit.
    pts = 0
    if 20 <= ctx["atr_percentile"] < 85:
        pts += 1
    elif ctx["atr_percentile"] >= 95:
        pts -= 1
    bd["volatility_fit"] = pts

    # Range quality (setup C only): a genuinely flat ADX is the fade's
    # best friend; trend-aligned components are structurally zero for
    # counter-trend fades, so range quality carries this weight instead.
    if setup == "C":
        bd["range_quality"] = 1 if ctx["adx"] < 17 else 0

    total = sum(bd.values())
    return total, bd


# ============================================================
# SETUP EVALUATION
# ============================================================

def _finalize_candidate(ctx, side, setup, stop_anchor, breakdown_extra=None):
    """Apply structural-stop clamping, cost filter and zone-room gate."""
    price = ctx["price"]
    av = ctx["atr"]
    entry = (
        price * (1 + SLIPPAGE_RATE)
        if side == "LONG"
        else price * (1 - SLIPPAGE_RATE)
    )

    raw_distance = abs(entry - stop_anchor)
    min_distance = max(
        STOP_ATR_MIN * av,
        entry * (FEE_RATE + SLIPPAGE_RATE) * 4.0,
    )
    max_distance = STOP_ATR_MAX * av
    distance = clamp(raw_distance, min_distance, max_distance)

    if side == "LONG":
        stop = entry - distance
    else:
        stop = entry + distance

    # Cost filter: the risk distance (our unit of expected movement)
    # must be a healthy multiple of the round-trip cost per unit.
    # Setup E uses its own lower multiple (V20.6, COST_FILTER_MULT_E):
    # its expected move is the trader consensus, which the structural
    # stop distance systematically understates.
    round_trip_cost = entry * ROUND_TRIP_COST_RATE
    cost_mult = COST_FILTER_MULT_E if setup == "E" else COST_FILTER_MULT
    if distance < cost_mult * round_trip_cost:
        return None, (
            f"コストフィルター（想定値幅が往復コストの"
            f"{cost_mult:g}倍未満）"
        )

    # V20.19 cost filter: a stop narrower than 0.70% of entry price
    # lets round-trip fees dominate the trade (aggregation
    # 2026-12-15: SL<0.70% EV -0.066R, fees 0.144R/trade).
    if distance / entry < MIN_SL_DISTANCE_PCT:
        return None, (
            "コストフィルター（損切り幅が価格の0.70%未満）"
        )

    # Zone room: never enter with < 1.5R of room to the opposing zone.
    # (Setup D opts out via _finalize_candidate_no_zone: the source
    # trader's own analysis replaces this gate.)
    structure = ctx["structure"]
    if side == "LONG":
        opposing = structure["resistance"]
        room = (opposing - entry) if opposing else None
    else:
        opposing = structure["support"]
        room = (entry - opposing) if opposing else None

    room_r = (room / distance) if room is not None else None
    if room_r is not None and room_r < MIN_ZONE_ROOM_R:
        return None, "対向ゾーンまでの距離が1.5R未満"

    total, bd = score_breakdown(ctx, side, setup)
    if breakdown_extra:
        for key, value in breakdown_extra.items():
            bd[key] = bd.get(key, 0) + value
        total = sum(bd.values())

    sign = 1.0 if side == "LONG" else -1.0
    candidate = {
        "side": side,
        "setup": setup,
        "regime": ctx["regime"],
        "score": total,
        "score_breakdown": bd,
        "entry_price": entry,
        "reference_price": price,
        "stop_price": stop,
        "initial_stop_price": stop,
        "risk_distance": distance,
        "targets": {
            "tp1_price": entry + sign * distance * TP1_AT_R,
            "tp2_price": entry + sign * distance * TP2_AT_R,
            "be_price": entry + sign * entry * ROUND_TRIP_COST_RATE,
        },
        "zone_room_r": room_r,
        "entry_rsi": ctx.get("rsi"),
        "atr_percentile": ctx.get("atr_percentile"),
        "sl_distance_pct": distance / entry,
        "support": structure["support"],
        "resistance": structure["resistance"],
        "atr": av,
    }
    return candidate, None


def _candidate_a(ctx, side):
    """Setup A: trend pullback to EMA21 / VWAP / zone + reversal trigger."""
    regime = ctx["regime"]
    want_regime = "TREND_UP" if side == "LONG" else "TREND_DOWN"
    if regime not in (want_regime, "NEUTRAL", "HIGH_VOLATILITY"):
        return None, "レジーム不一致"

    want = "UP" if side == "LONG" else "DOWN"
    against = "DOWN" if side == "LONG" else "UP"
    if ctx["trend_1h"] != want or ctx["trend_4h"] == against:
        return None, "上位足バイアス不一致"

    candles = ctx["candles"]
    av = ctx["atr"]
    price = ctx["price"]
    last = candles[-1]
    prev = candles[-2]

    anchors = [ctx["ema21"], ctx["vwap"]]
    zone = (
        ctx["structure"]["support"] if side == "LONG"
        else ctx["structure"]["resistance"]
    )
    if zone:
        anchors.append(zone)
    anchors = [a for a in anchors if a and a > 0]

    if side == "LONG":
        recent_extreme = min(c["l"] for c in candles[-3:])
        pulled = any(
            abs(recent_extreme - anchor) <= 0.35 * av for anchor in anchors
        )
        held = price >= min(anchors) - 0.5 * av if anchors else False
        trigger = (
            last["c"] > prev["h"]
            or (last["c"] > ctx["ema9"] and prev["c"] <= ctx["ema9_prev"])
        )
        swing_anchor = ctx["structure"]["last_swing_low"]
        fallback = min(c["l"] for c in candles[-10:])
    else:
        recent_extreme = max(c["h"] for c in candles[-3:])
        pulled = any(
            abs(recent_extreme - anchor) <= 0.35 * av for anchor in anchors
        )
        held = price <= max(anchors) + 0.5 * av if anchors else False
        trigger = (
            last["c"] < prev["l"]
            or (last["c"] < ctx["ema9"] and prev["c"] >= ctx["ema9_prev"])
        )
        swing_anchor = ctx["structure"]["last_swing_high"]
        fallback = max(c["h"] for c in candles[-10:])

    if not pulled:
        return None, "押し目/戻りが未形成"
    if not held:
        return None, "押し目が深すぎる"
    if not trigger:
        return None, "反転トリガー未発生"

    anchor = swing_anchor if swing_anchor else fallback
    if side == "LONG":
        stop_anchor = anchor - STOP_STRUCT_BUFFER_ATR * av
    else:
        stop_anchor = anchor + STOP_STRUCT_BUFFER_ATR * av

    extra = {"zone_value": 1}
    candidate, reason = _finalize_candidate(
        ctx, side, "A", stop_anchor, extra
    )
    if candidate is None:
        return None, reason
    threshold = MIN_SCORE + (1 if regime == "HIGH_VOLATILITY" else 0)
    if candidate["score"] < threshold:
        return None, f"スコア不足 {candidate['score']}<{threshold}"
    return candidate, None


def _candidate_b(ctx, side):
    """Setup B: volume-confirmed breakout of the prior 20-bar range."""
    if ctx["regime"] == "RANGE":
        return None, "レンジレジームではブレイクアウト禁止"

    against = "DOWN" if side == "LONG" else "UP"
    if ctx["trend_4h"] == against or ctx["trend_1h"] == against:
        return None, "上位足が逆行"

    candles = ctx["candles"]
    last = candles[-1]
    prior = candles[-21:-1]
    if len(prior) < 20:
        return None, "データ不足"

    if ctx["relative_volume"] < 1.5:
        return None, "出来高不足"

    body = abs(last["c"] - last["o"])
    span = max(last["h"] - last["l"], 0.01)
    if body / span < 0.55:
        return None, "ブレイク足の実体が弱い"

    av = ctx["atr"]
    if side == "LONG":
        level = max(c["h"] for c in prior)
        if not last["c"] > level:
            return None, "ブレイク未成立"
        stop_anchor = level - 0.25 * av
    else:
        level = min(c["l"] for c in prior)
        if not last["c"] < level:
            return None, "ブレイク未成立"
        stop_anchor = level + 0.25 * av

    candidate, reason = _finalize_candidate(ctx, side, "B", stop_anchor)
    if candidate is None:
        return None, reason
    if candidate["score"] < MIN_SCORE:
        return None, f"スコア不足 {candidate['score']}<{MIN_SCORE}"
    return candidate, None


def _candidate_c(ctx, side):
    """Setup C: range fade at a zone edge with RSI extreme (half risk)."""
    if ctx["regime"] != "RANGE":
        return None, "レンジレジーム限定"

    candles = ctx["candles"]
    last = candles[-1]
    prev = candles[-2]
    av = ctx["atr"]
    structure = ctx["structure"]

    # The extreme is checked over the last 3 bars: on the confirmation
    # (trigger) bar itself, RSI/BB have usually already snapped back,
    # so requiring the extreme on the trigger bar would veto the very
    # reversal the setup is designed to catch.
    closes = [c["c"] for c in candles]
    extremes = []
    for back in range(3):
        sub = closes[:len(closes) - back] if back else closes
        if len(sub) < 30:
            break
        extremes.append((rsi(sub), bollinger(sub)["position"]))

    if side == "LONG":
        zone = structure["support"]
        if not zone:
            return None, "サポートゾーンなし"
        near = min(c["l"] for c in candles[-3:]) <= zone + 0.3 * av
        extreme = any(
            rv <= 32 or pos <= 0.10 for rv, pos in extremes
        )
        trigger = last["c"] > last["o"] and last["c"] > prev["c"]
        stop_anchor = zone - STOP_STRUCT_BUFFER_ATR * av
    else:
        zone = structure["resistance"]
        if not zone:
            return None, "レジスタンスゾーンなし"
        near = max(c["h"] for c in candles[-3:]) >= zone - 0.3 * av
        extreme = any(
            rv >= 68 or pos >= 0.90 for rv, pos in extremes
        )
        trigger = last["c"] < last["o"] and last["c"] < prev["c"]
        stop_anchor = zone + STOP_STRUCT_BUFFER_ATR * av

    if not near:
        return None, "ゾーン端に未到達"
    if not extreme:
        return None, "RSI/BB極値でない"
    if not trigger:
        return None, "反転トリガー未発生"

    extra = {"zone_value": 1}
    candidate, reason = _finalize_candidate(
        ctx, side, "C", stop_anchor, extra
    )
    if candidate is None:
        return None, reason
    if candidate["score"] < MIN_SCORE_C:
        return None, f"スコア不足 {candidate['score']}<{MIN_SCORE_C}"
    return candidate, None


def _f_zone_gate_rejected(candidate):
    """V20.22: setup F with < 0.5R of room to the opposing zone.

    Both directions. Missing zone_room_r does not reject (see
    the V20.22 build note): no opposing zone on record is a
    data gap, not evidence of a wall in front of the entry.
    """
    if candidate.get("setup") != "F":
        return False
    room_r = candidate.get("zone_room_r")
    return room_r is not None and room_r < F_MIN_ZONE_ROOM_R


def _candidate_f(ctx, side):
    """Setup F: trend continuation (momentum) entry.

    A pullback (A) and a range break (B) both demand a precise shape;
    in a one-way trend day neither forms and the engine sits the whole
    move out. F instead requires an established, fully aligned trend
    (regime + 1h + 4h + ADX) and enters on a momentum trigger: a close
    through the prior F_BREAK_BARS extreme, or an EMA9 resumption
    cross. Exhaustion guards (RSI band, EMA21 distance, single-bar
    range) keep it from chasing climaxes or capitulation prints. The
    shared confluence score must still reach MIN_SCORE, and the stop
    is structural exactly like setup A. Because a momentum entry
    targets continuation *through* the opposing zone, a zone-room
    veto alone falls back to the no-zone finalize (same pattern as
    setup D); the cost filter still applies.
    """
    want_regime = "TREND_UP" if side == "LONG" else "TREND_DOWN"
    want = "UP" if side == "LONG" else "DOWN"
    regime = ctx["regime"]
    if regime == "HIGH_VOLATILITY":
        # A violent one-way trend classifies as HIGH_VOLATILITY
        # (ATR percentile spike), not TREND_* — on 2026-10-30 the
        # whole -6.7% waterfall carried this label while 1h/4h were
        # already DOWN and ADX was 41-56. Accept it only with full
        # timeframe alignment and a stronger ADX; directionless
        # volatility stays excluded.
        if not (
            ctx["trend_15m"] == want
            and ctx["trend_1h"] == want
            and ctx["trend_4h"] == want
        ):
            return None, "高ボラティリティで方向が揃っていない"
        if ctx["adx"] < F_HV_MIN_ADX:
            return None, "ADX不足（高ボラティリティ時）"
    elif regime != want_regime:
        return None, "レジーム不一致（確立したトレンド限定）"

    if ctx["trend_1h"] != want or ctx["trend_4h"] != want:
        return None, "上位足バイアス不一致"

    if ctx["adx"] < ADX_TREND:
        return None, "ADX不足（トレンド強度）"

    candles = ctx["candles"]
    if len(candles) < F_BREAK_BARS + 2:
        return None, "データ不足"
    last = candles[-1]
    prev = candles[-2]
    av = ctx["atr"]
    price = ctx["price"]
    rv = ctx["rsi"]

    # Exhaustion guards.
    if side == "LONG":
        if not (F_RSI_LONG_MIN <= rv <= F_RSI_LONG_MAX):
            return None, "RSIが継続エントリー帯域外"
    else:
        if not (F_RSI_SHORT_MIN <= rv <= F_RSI_SHORT_MAX):
            return None, "RSIが継続エントリー帯域外"
    if abs(price - ctx["ema21"]) > F_MAX_EMA21_DIST_ATR * av:
        return None, "EMA21から乖離しすぎ（追いかけ防止）"
    if (last["h"] - last["l"]) > F_MAX_BAR_ATR * av:
        return None, "単一足の急変（ブローオフ）"

    # Momentum trigger.
    prior = candles[-(F_BREAK_BARS + 1):-1]
    if side == "LONG":
        level = max(c["h"] for c in prior)
        brk = last["c"] > level
        resume = (
            last["c"] > ctx["ema9"] and prev["c"] <= ctx["ema9_prev"]
        )
        swing_anchor = ctx["structure"]["last_swing_low"]
        fallback = min(c["l"] for c in candles[-10:])
    else:
        level = min(c["l"] for c in prior)
        brk = last["c"] < level
        resume = (
            last["c"] < ctx["ema9"] and prev["c"] >= ctx["ema9_prev"]
        )
        swing_anchor = ctx["structure"]["last_swing_high"]
        fallback = max(c["h"] for c in candles[-10:])

    if not (brk or resume):
        return None, "継続トリガー未発生"

    anchor = swing_anchor if swing_anchor else fallback
    if side == "LONG":
        stop_anchor = anchor - STOP_STRUCT_BUFFER_ATR * av
    else:
        stop_anchor = anchor + STOP_STRUCT_BUFFER_ATR * av

    extra = {"trend_continuation": 1}
    candidate, reason = _finalize_candidate(
        ctx, side, "F", stop_anchor, extra
    )
    if candidate is None and reason and "対向ゾーン" in reason:
        candidate = _finalize_candidate_no_zone_as(
            ctx, side, stop_anchor, "F", extra
        )
        if candidate is None:
            return None, "コストフィルター（F）"
    if candidate is None:
        return None, reason
    if candidate["score"] < MIN_SCORE:
        return None, f"スコア不足 {candidate['score']}<{MIN_SCORE}"
    if _f_zone_gate_rejected(candidate):
        # V20.22 shadow record: keep the rejected candidate so
        # the gate can be falsified forward (main cycle writes
        # it to state events, deduped per candle+side).
        ctx.setdefault("f_zone_rejected", []).append({
            "side": candidate["side"],
            "setup": "F",
            "regime": candidate.get("regime"),
            "score": candidate["score"],
            "zone_room_r": candidate["zone_room_r"],
            "entry_price": candidate["entry_price"],
            "stop_price": candidate["stop_price"],
            "tp1_price": candidate["targets"]["tp1_price"],
            "tp2_price": candidate["targets"]["tp2_price"],
            "risk_distance": candidate["risk_distance"],
            "entry_rsi": candidate.get("entry_rsi"),
            "atr_percentile": candidate.get("atr_percentile"),
        })
        return None, (
            f"F zone-roomゲート（進行余地"
            f"{candidate['zone_room_r']:.3f}R<0.5R）"
        )
    return candidate, None


def _candidate_h(ctx, side):
    """Setup H (V21.0 APEX): 4h Donchian-55 breakout + 1d macro trend.

    Walk-Forward validated across 2.3y (4h), 7m (1h + real funding),
    and 52d (15m exact tick) under fixed 40x / 25-50% margin rules:
      - Daily macro trend aligned (1d EMA20 vs EMA50 +/- 0.1%)
      - Closed 4h close breaks prior 55-bar high (LONG) / low (SHORT)
      - Volatility expansion: 4h ATR(14) > trailing 50-bar mean ATR
      - Directional quality: 4h Kaufman ER(10) >= 0.30
      - Funding crowding guard: avoid crowded side (|funding| >= 0.03%/h)
      - 40x-safe stop: raw 1.5 x ATR(4h) in [0.70%, 3.50%], hard-capped
        at 1.60% of entry price.
    """
    apex = ctx.get("apex") or {}
    if not apex.get("ready"):
        return None, "4h/1dデータ不足"

    want = "UP" if side == "LONG" else "DOWN"
    if apex.get("trend_1d") != want:
        return None, f"日足マクロ不一致（1d={apex.get('trend_1d')}）"

    if not apex.get("atr_expanding"):
        return None, "4h ATR未拡張（ATR<=SMA50）"

    er4 = apex.get("er10_4h")
    if er4 is None or er4 < APEX_ER_MIN:
        er_txt = f"{er4:.2f}" if er4 is not None else "N/A"
        return None, f"4h効率比不足（ER10={er_txt}<{APEX_ER_MIN:.2f}）"

    c4_close = apex.get("close_4h")
    if side == "LONG":
        brk_level = apex.get("channel_high")
        if not (c4_close and brk_level and c4_close > brk_level):
            return None, (
                f"4h Donchian-55未突破"
                f"（4h終値{f(c4_close):.0f}<={f(brk_level):.0f}）"
            )
    else:
        brk_level = apex.get("channel_low")
        if not (c4_close and brk_level and c4_close < brk_level):
            return None, (
                f"4h Donchian-55未突破"
                f"（4h終値{f(c4_close):.0f}>={f(brk_level):.0f}）"
            )

    funding = f(ctx.get("funding"))
    if side == "LONG" and funding >= APEX_FUNDING_MAX:
        return None, f"Funding過熱ロング回避（{funding * 100:.4f}%/h）"
    if side == "SHORT" and funding <= -APEX_FUNDING_MAX:
        return None, f"Funding過熱ショート回避（{funding * 100:.4f}%/h）"

    breadth = apex.get("cross_asset") or {}
    if APEX_CROSS_ASSET_ENABLED and breadth.get("available", 0) > 0:
        b_ok = (
            breadth.get("long_ok", True)
            if side == "LONG"
            else breadth.get("short_ok", True)
        )
        if not b_ok:
            dirs = breadth.get("directions") or {}
            d_txt = "/".join(f"{k}={v}" for k, v in dirs.items())
            return None, f"クロスアセット市場幅不一致（{d_txt}）"

    price = ctx["price"]
    entry = (
        price * (1 + SLIPPAGE_RATE)
        if side == "LONG"
        else price * (1 - SLIPPAGE_RATE)
    )
    atr4 = f(apex.get("atr_4h"))
    if entry <= 0 or atr4 <= 0:
        return None, "価格/ATR不正"

    raw_distance = APEX_STOP_ATR * atr4
    raw_sl_pct = raw_distance / entry
    if raw_sl_pct < MIN_SL_DISTANCE_PCT:
        return None, (
            f"コストフィルター（4h損切り幅{raw_sl_pct * 100:.2f}%<0.70%）"
        )
    if raw_sl_pct > APEX_SL_MAX_RAW_PCT:
        return None, (
            f"異常ボラ回避（4h損切り幅{raw_sl_pct * 100:.2f}%>"
            f"{APEX_SL_MAX_RAW_PCT * 100:.2f}%）"
        )

    distance = min(raw_distance, entry * APEX_SL_HARD_CAP_PCT)
    sign = 1.0 if side == "LONG" else -1.0
    stop = entry - sign * distance

    bd = {
        "macro_1d": 3,
        "donchian_55_4h": 3,
        "atr_expansion": 2,
        "efficiency_ratio": 2,
        "funding_clear": 1,
        "cross_asset_breadth": 1,
    }
    structure = ctx["structure"]
    if side == "LONG":
        opposing = structure["resistance"]
        room = (opposing - entry) if opposing else None
    else:
        opposing = structure["support"]
        room = (entry - opposing) if opposing else None
    room_r = (room / distance) if room is not None and distance > 0 else None

    candidate = {
        "side": side,
        "setup": "H",
        "regime": ctx["regime"],
        "score": sum(bd.values()),
        "score_breakdown": bd,
        "entry_price": entry,
        "reference_price": price,
        "stop_price": stop,
        "initial_stop_price": stop,
        "risk_distance": distance,
        "targets": {
            "tp1_price": entry + sign * distance * 2.0,
            "tp2_price": entry + sign * distance * 4.0,
            "be_price": entry + sign * entry * ROUND_TRIP_COST_RATE,
        },
        "zone_room_r": room_r,
        "entry_rsi": ctx.get("rsi"),
        "atr_percentile": ctx.get("atr_percentile"),
        "sl_distance_pct": distance / entry,
        "support": structure["support"],
        "resistance": structure["resistance"],
        "atr": atr4,
        "breakout_level": brk_level,
        "apex_4h_ts": apex.get("candle_4h_ts", 0),
        "apex_er10": er4,
        "apex_atr_4h": atr4,
        "cross_asset_dirs": breadth.get("directions") or {},
    }
    return candidate, None


_SETUP_FUNCS = {
    "A": _candidate_a,
    "B": _candidate_b,
    "C": _candidate_c,
    "F": _candidate_f,
    "H": _candidate_h,
}


def _finalize_candidate_no_zone_as(ctx, side, stop_anchor, setup,
                                   breakdown_extra=None):
    """_finalize_candidate with the zone-room gate relaxed.

    Used by setup D (the source trader's own analysis replaces the
    gate) and by setup F when the zone-room check is the only veto
    (a momentum entry targets continuation through the zone). The
    cost filter and stop clamping still apply.
    """
    global MIN_ZONE_ROOM_R
    saved = MIN_ZONE_ROOM_R
    MIN_ZONE_ROOM_R = 0.0
    try:
        candidate, _reason = _finalize_candidate(
            ctx, side, setup, stop_anchor, breakdown_extra
        )
    finally:
        MIN_ZONE_ROOM_R = saved
    return candidate


def _finalize_candidate_no_zone(ctx, side, stop_anchor):
    """_finalize_candidate with the zone-room gate relaxed (setup D).

    The cost filter and stop clamping inside _finalize_candidate
    still apply; only the opposing-zone room check is skipped.
    """
    return _finalize_candidate_no_zone_as(ctx, side, stop_anchor, "D")


def _finalize_candidate_no_zone_e(ctx, side, stop_anchor):
    """_finalize_candidate with the zone-room gate relaxed (setup E).

    Identical contract to the setup D variant; only the setup tag
    written into the candidate differs.
    """
    return _finalize_candidate_no_zone_as(ctx, side, stop_anchor, "E")


def evaluate_entry(ctx, allowed_setups=None):
    """Return (best_candidate, per_side_scores, rejection_notes,
    all_candidates). all_candidates (V20.15) lists every formed
    candidate, not just the best, for the entry funnel."""
    if allowed_setups is None:
        allowed_setups = (
            APEX_LIVE_SETUPS if APEX_ENABLED else ("A", "B", "C", "F")
        )
    best = None
    side_scores = {"LONG": 0, "SHORT": 0}
    notes = []
    candidates = []

    for side in ("LONG", "SHORT"):
        for setup in ("H", "A", "B", "C", "F"):
            if setup not in allowed_setups:
                continue
            candidate, reason = _SETUP_FUNCS[setup](ctx, side)
            if candidate is not None:
                candidates.append(candidate)
                side_scores[side] = max(
                    side_scores[side], candidate["score"]
                )
                if best is None or candidate["score"] > best["score"]:
                    best = candidate
            elif reason:
                notes.append(f"{setup}/{side}: {reason}")

    return best, side_scores, notes, candidates



# ============================================================
# COPY TRADING (Setup D, V20.3)
# ============================================================

def _copy_config_traders():
    """Validated, enabled entries from the COPY_TRADERS config list."""
    out = []
    for t in COPY_TRADERS:
        if not isinstance(t, dict):
            continue
        addr = str(t.get("address", "")).lower()
        if not addr.startswith("0x") or len(addr) != 42:
            continue
        if not t.get("enabled", True):
            continue
        out.append({
            "address": addr,
            "label": str(t.get("label", addr[:10])),
        })
    return out


def _copy_book(s):
    book = s.setdefault("copy", {"last_recheck_ts": 0, "traders": {}})
    if not isinstance(book.get("traders"), dict):
        book["traders"] = {}
    return book


def _copy_rec(book, meta):
    return book["traders"].setdefault(meta["address"], {
        "label": meta["label"],
        "snapshot": None,
        "auto_disabled": False,
        "disabled_reason": None,
        "disabled_ts": 0,
        "last_error_ts": 0,
        "reeval": None,
    })


def fetch_trader_btc_position(address):
    """Current BTC position of a trader; None on API error.

    Returns {"side": "LONG"/"SHORT"/None, "szi": float,
    "entry_px": float|None}. side=None means confirmed flat.
    """
    try:
        data = post({"type": "clearinghouseState", "user": address})
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    for ap in data.get("assetPositions", []):
        p = ap.get("position", {})
        if p.get("coin") == COIN:
            szi = f(p.get("szi"))
            if szi == 0:
                return {"side": None, "szi": 0.0, "entry_px": None}
            return {
                "side": "LONG" if szi > 0 else "SHORT",
                "szi": szi,
                "entry_px": f(p.get("entryPx")) or None,
            }
    return {"side": None, "szi": 0.0, "entry_px": None}


def fetch_trader_fills(address, start_ms, end_ms, coin=None):
    """userFillsByTime; None on API error. Optionally one coin only."""
    try:
        data = post({
            "type": "userFillsByTime",
            "user": address,
            "startTime": int(start_ms),
            "endTime": int(end_ms),
        })
    except Exception:
        return None
    if not isinstance(data, list):
        return None
    if coin is not None:
        data = [x for x in data if x.get("coin") == coin]
    return data


def update_copy_tracking(s, now_s):
    """Poll tracked traders; return fresh/stale entry signals.

    Snapshot diffing (per trader, stored in state):
      flat -> LONG/SHORT : "OPEN"
      LONG <-> SHORT     : "FLIP" (fresh open of the new side)
      LONG/SHORT -> flat : source exit (no entry signal; open copy
                           positions are closed by the source-exit
                           check in main)
      same side          : no signal (scaling in/out is not chased)

    The source event time is estimated from the trader's BTC fills
    since the previous snapshot. If no fill is found in that window
    (e.g. first poll finds a long-standing position), the signal is
    marked stale so we never copy an old entry blind.
    """
    signals = []
    book = _copy_book(s)
    configured = {t["address"]: t for t in _copy_config_traders()}

    # Tracking follows the config list exactly.
    for addr in list(book["traders"].keys()):
        if addr not in configured:
            del book["traders"][addr]

    for addr, meta in configured.items():
        rec = _copy_rec(book, meta)
        rec["label"] = meta["label"]
        if rec.get("auto_disabled"):
            continue

        current = fetch_trader_btc_position(addr)
        if current is None:
            rec["last_error_ts"] = now_s
            continue

        prev = rec.get("snapshot") or {}
        prev_side = prev.get("side")
        cur_side = current["side"]

        event_ts = prev.get("event_ts")
        if cur_side is not None and cur_side != prev_side:
            since = prev.get("updated_ts") or (now_s - 3600)
            fills = fetch_trader_fills(
                addr, since * 1000, now_s * 1000, coin=COIN
            )
            opens = [
                x for x in (fills or [])
                if str(x.get("dir", "")).startswith("Open")
            ]
            pool = opens or (fills or [])
            event_ts = (
                max(int(x["time"]) for x in pool) / 1000.0
                if pool else None
            )
            age = (now_s - event_ts) if event_ts is not None else None
            kind = "OPEN" if prev_side is None else "FLIP"
            signals.append({
                "kind": kind,
                "address": addr,
                "label": meta["label"],
                "side": cur_side,
                "source_entry_price": current["entry_px"],
                "source_event_ts": event_ts,
                "detected_ts": now_s,
                "age_seconds": age,
                "fresh": (
                    age is not None
                    and age <= COPY_SIGNAL_MAX_AGE_SECONDS
                ),
            })
            event(
                s, "COPY_SIGNAL_" + kind,
                trader=addr, label=meta["label"], side=cur_side,
                source_entry_price=current["entry_px"],
                source_event_ts=(
                    int(event_ts) if event_ts is not None else None
                ),
                age_seconds=(int(age) if age is not None else None),
                fresh=signals[-1]["fresh"],
            )
        elif cur_side is None and prev_side is not None:
            event(
                s, "COPY_SOURCE_FLAT",
                trader=addr, label=meta["label"],
                previous_side=prev_side,
            )

        rec["snapshot"] = {
            "side": cur_side,
            "szi": current["szi"],
            "entry_px": current["entry_px"],
            "event_ts": event_ts,
            "updated_ts": now_s,
        }

    return signals


def copy_source_side(s, pos):
    """Last confirmed side of the position's source trader.

    Returns "LONG"/"SHORT", None (confirmed flat), or "UNKNOWN"
    when we have no snapshot (never exit on missing data).
    """
    addr = pos.get("source_trader")
    if not addr:
        return "UNKNOWN"
    rec = (_copy_book(s)["traders"].get(addr) or {})
    snap = rec.get("snapshot")
    if not snap:
        return "UNKNOWN"
    return snap.get("side")


def reevaluate_copy_traders(s, now_s):
    """Daily re-evaluation: auto-disable inactive or decaying traders.

    Rules (trailing COPY_INACTIVE_DAYS window, all coins for the
    activity check, fills capped by the API at the most recent 2000):
      * no fills at all in the window -> disabled (inactive)
      * >= COPY_MIN_CLOSES_30D closes and (win rate <
        COPY_MIN_WIN_RATE_30D or realized PnL < 0) -> disabled
    API errors never disable anyone (fail-open).
    """
    book = _copy_book(s)
    if now_s - i(book.get("last_recheck_ts"))             < COPY_RECHECK_INTERVAL_SECONDS:
        return
    book["last_recheck_ts"] = now_s

    start_ms = (now_s - COPY_INACTIVE_DAYS * 86400) * 1000
    for meta in _copy_config_traders():
        addr = meta["address"]
        rec = _copy_rec(book, meta)
        if rec.get("auto_disabled"):
            continue
        fills = fetch_trader_fills(addr, start_ms, now_s * 1000)
        if fills is None:
            continue
        closes = [
            f(x.get("closedPnl"))
            for x in fills
            if f(x.get("closedPnl")) != 0.0
        ]
        wins = sum(1 for p in closes if p > 0)
        win_rate = wins / len(closes) if closes else 0.0
        realized = sum(closes)
        rec["reeval"] = {
            "ts": now_s,
            "fills": len(fills),
            "closes": len(closes),
            "win_rate": round(win_rate, 4),
            "realized_pnl": round(realized, 2),
        }
        reason = None
        if not fills:
            reason = "inactive_30d"
        elif len(closes) >= COPY_MIN_CLOSES_30D and (
            win_rate < COPY_MIN_WIN_RATE_30D or realized < 0
        ):
            reason = "performance_decay_30d"
        if reason:
            rec["auto_disabled"] = True
            rec["disabled_reason"] = reason
            rec["disabled_ts"] = now_s
            event(
                s, "COPY_TRADER_AUTO_DISABLED",
                trader=addr, label=meta["label"], reason=reason,
                closes=len(closes), win_rate=round(win_rate, 4),
                realized_pnl=round(realized, 2),
            )


def _candidate_copy(ctx, side, signal):
    """Setup D candidate: direction from the source trader.

    Everything else stays house rules: structural stop from the
    recent swing (clamped exactly like setup A) and the cost filter.
    There is deliberately no confluence score and no zone-room gate:
    the source trader's analysis replaces ours, so those gates would
    veto the very signals this setup exists to follow. Risk controls,
    the event filter and the V20.2 exit engine still apply unchanged.
    """
    candles = ctx["candles"]
    av = ctx["atr"]
    structure = ctx["structure"]
    if side == "LONG":
        anchor = structure["last_swing_low"] or min(
            c["l"] for c in candles[-10:]
        )
        stop_anchor = anchor - STOP_STRUCT_BUFFER_ATR * av
    else:
        anchor = structure["last_swing_high"] or max(
            c["h"] for c in candles[-10:]
        )
        stop_anchor = anchor + STOP_STRUCT_BUFFER_ATR * av

    candidate, reason = _finalize_candidate(ctx, side, "D", stop_anchor)
    if candidate is None:
        # _finalize_candidate also enforces the zone-room gate; for a
        # copy signal the only acceptable house vetoes are the cost
        # filter and stop construction, so rebuild without the gate.
        if reason and "対向ゾーン" not in reason:
            return None, reason
        candidate = _finalize_candidate_no_zone(ctx, side, stop_anchor)
        if candidate is None:
            return None, "コストフィルター（コピー）"
    candidate["score"] = 0
    candidate["score_breakdown"] = {"copy_signal": 0}
    candidate["source_trader"] = signal["address"]
    candidate["source_trader_label"] = signal["label"]
    candidate["source_entry_price"] = signal.get("source_entry_price")
    candidate["copy_source_event_ts"] = signal.get("source_event_ts")
    candidate["copy_detection_lag_seconds"] = (
        signal["detected_ts"] - signal["source_event_ts"]
        if signal.get("source_event_ts") is not None else None
    )
    return candidate, None


def _copy_dashboard_payload(s):
    book = s.get("copy") or {}
    traders = []
    for meta in _copy_config_traders():
        rec = (book.get("traders") or {}).get(meta["address"]) or {}
        snap = rec.get("snapshot") or {}
        traders.append({
            "address": meta["address"],
            "label": meta["label"],
            "side": snap.get("side"),
            "source_entry_price": snap.get("entry_px"),
            "auto_disabled": bool(rec.get("auto_disabled")),
            "disabled_reason": rec.get("disabled_reason"),
            "reeval": rec.get("reeval"),
        })
    return {
        "enabled": bool(traders),
        "follow_source_exit": COPY_FOLLOW_SOURCE_EXIT,
        "signal_max_age_seconds": COPY_SIGNAL_MAX_AGE_SECONDS,
        "traders": traders,
    }



# ============================================================
# CONSENSUS TRADING (Setup E, V20.4)
# ============================================================

def _consensus_config_traders():
    """Validated, enabled entries from CONSENSUS_TRADERS."""
    out = []
    for t in CONSENSUS_TRADERS:
        if not isinstance(t, dict):
            continue
        addr = str(t.get("address", "")).lower()
        if not addr.startswith("0x") or len(addr) != 42:
            continue
        if not t.get("enabled", True):
            continue
        out.append({
            "address": addr,
            "label": str(t.get("label", addr[:10])),
        })
    return out


def _consensus_book(s):
    book = s.setdefault("consensus", {
        "last_recheck_ts": 0, "traders": {}, "current": None,
    })
    if not isinstance(book.get("traders"), dict):
        book["traders"] = {}
    return book


def _consensus_rec(book, meta):
    return book["traders"].setdefault(meta["address"], {
        "label": meta["label"],
        "snapshot": None,
        "auto_disabled": False,
        "disabled_reason": None,
        "disabled_ts": 0,
        "last_error_ts": 0,
        "reeval": None,
    })


def compute_consensus(members):
    """Aggregate member sides into a consensus reading.

    `members` is a list of {"address", "label", "side"} for every
    successfully polled, enabled pool member (side None = flat).
    Ratios are shares of *positioned* members (flat members are
    counted but do not vote). The reading is valid only when at
    least CONSENSUS_MIN_FETCHED members were polled; callers must
    treat an invalid reading as "unknown" (fail-open).
    """
    long_n = sum(1 for m in members if m.get("side") == "LONG")
    short_n = sum(1 for m in members if m.get("side") == "SHORT")
    flat_n = sum(1 for m in members if m.get("side") is None)
    positioned = long_n + short_n
    return {
        "fetched": len(members),
        "long_count": long_n,
        "short_count": short_n,
        "flat_count": flat_n,
        "positioned": positioned,
        "long_ratio": (long_n / positioned) if positioned else 0.0,
        "short_ratio": (short_n / positioned) if positioned else 0.0,
        "valid": len(members) >= CONSENSUS_MIN_FETCHED,
        "members": members,
    }


def consensus_entry_side(reading, enabled_pool):
    """Direction to enter for Setup E, or None.

    Gates (all must hold): the reading is valid, the enabled pool
    has not fallen below CONSENSUS_MIN_POOL (safety valve), at
    least CONSENSUS_MIN_ACTIVE members hold a BTC position, and
    one side holds >= CONSENSUS_ENTRY_RATIO of positioned members.
    """
    if not reading or not reading.get("valid"):
        return None
    if enabled_pool < CONSENSUS_MIN_POOL:
        return None
    if reading["positioned"] < CONSENSUS_MIN_ACTIVE:
        return None
    if reading["long_ratio"] >= CONSENSUS_ENTRY_RATIO:
        return "LONG"
    if reading["short_ratio"] >= CONSENSUS_ENTRY_RATIO:
        return "SHORT"
    return None


def consensus_exit_reason(reading, position_side):
    """Exit verdict for an open Setup E position.

    Returns "CONSENSUS_FLIP" when the opposite side reaches the
    entry ratio, "CONSENSUS_LOST" when the held side's share of
    positioned members falls below CONSENSUS_EXIT_RATIO (including
    everyone going flat), or None. An invalid reading (too many
    poll errors) never forces an exit.
    """
    if not reading or not reading.get("valid"):
        return None
    if position_side not in ("LONG", "SHORT"):
        return None
    positioned = reading["positioned"]
    if positioned == 0:
        return "CONSENSUS_LOST"
    own = (reading["long_count"] if position_side == "LONG"
           else reading["short_count"])
    opp = positioned - own
    if opp / positioned >= CONSENSUS_ENTRY_RATIO:
        return "CONSENSUS_FLIP"
    if own / positioned < CONSENSUS_EXIT_RATIO:
        return "CONSENSUS_LOST"
    return None


def update_consensus_tracking(s, now_s):
    """Poll every enabled pool member's BTC position; aggregate.

    Stores the reading in state (dashboard + exit checks) and
    returns it. Members whose poll fails keep their previous
    snapshot out of the aggregate (they simply do not vote this
    cycle); if too few polls succeed the reading is invalid.
    """
    book = _consensus_book(s)
    configured = {t["address"]: t
                  for t in _consensus_config_traders()}

    for addr in list(book["traders"].keys()):
        if addr not in configured:
            del book["traders"][addr]

    members = []
    enabled_pool = 0
    for addr, meta in configured.items():
        rec = _consensus_rec(book, meta)
        rec["label"] = meta["label"]
        if rec.get("auto_disabled"):
            continue
        enabled_pool += 1
        current = fetch_trader_btc_position(addr)
        if current is None:
            rec["last_error_ts"] = now_s
            continue
        rec["snapshot"] = {
            "side": current["side"],
            "szi": current["szi"],
            "entry_px": current["entry_px"],
            "updated_ts": now_s,
        }
        members.append({
            "address": addr,
            "label": meta["label"],
            "side": current["side"],
        })

    reading = compute_consensus(members)
    reading["ts"] = now_s
    reading["enabled_pool"] = enabled_pool
    book["current"] = reading
    return reading


def _fetch_btc_fills_paginated(address, start_ms, end_ms,
                               max_pages=10):
    """All BTC fills in [start_ms, end_ms], paginated.

    bot.fetch_trader_fills takes a single userFillsByTime page
    (<= 2000 fills, oldest first). For multi-coin high-volume
    accounts that slice can contain zero BTC fills - or only a
    stale fragment - which produced flatly wrong re-evaluation
    verdicts in testing (the pool's best trailing-30d BTC earner,
    +$307k over 2,718 closes, was read as a 0% win rate / -$33.6k
    and auto-disabled). Returns None on API error.
    """
    out = []
    start = start_ms
    for _ in range(max_pages):
        try:
            page = post({
                "type": "userFillsByTime", "user": address,
                "startTime": start, "endTime": end_ms,
            })
        except Exception:
            return None
        if not page:
            break
        out.extend(x for x in page if x.get("coin") == "BTC")
        last = max(int(x["time"]) for x in page)
        if len(page) < 2000 or last >= end_ms - 1000:
            break
        start = last + 1
    out.sort(key=lambda x: int(x["time"]))
    return out


def reevaluate_consensus_traders(s, now_s):
    """Daily re-evaluation of the consensus pool (BTC fills only).

    Cadence and thresholds follow the Setup D re-evaluation, with
    two evidence-driven deviations, both forced by the first
    production-state migration run (2026-10-30):

    1. Fills are fetched paginated and counted for BTC only (the
       pool votes on BTC and was selected on BTC records). The
       single-page all-coin count used for Setup D read the
       pool's best trailing-30d BTC earner (+$307k, 2,718 closes)
       as a 0% win rate / -$33.6k loss and auto-disabled it on a
       stale slice, and disabled three more members on non-BTC
       results - tripping the min-pool valve on day one.
    2. The performance rule needs BOTH a negative realized PnL
       and a sub-threshold win rate. Setup D's OR form retires
       profitable trend followers: the pool's whale member runs a
       structural ~27% win rate at a 6.4 payoff ratio and printed
       +$79k of BTC realized PnL in the trailing 30 days - the
       win-rate clause alone would have disabled it on day one.
       The martingale signature that clause targets is a
       selection-time screen and is already applied there.

    API errors never disable anyone.
    """
    book = _consensus_book(s)
    if now_s - i(book.get("last_recheck_ts")) \
            < COPY_RECHECK_INTERVAL_SECONDS:
        return
    book["last_recheck_ts"] = now_s

    start_ms = (now_s - COPY_INACTIVE_DAYS * 86400) * 1000
    for meta in _consensus_config_traders():
        addr = meta["address"]
        rec = _consensus_rec(book, meta)
        if rec.get("auto_disabled"):
            continue
        fills = _fetch_btc_fills_paginated(
            addr, start_ms, now_s * 1000
        )
        if fills is None:
            continue
        closes = [
            f(x.get("closedPnl"))
            for x in fills
            if f(x.get("closedPnl")) != 0.0
        ]
        wins = sum(1 for p in closes if p > 0)
        win_rate = wins / len(closes) if closes else 0.0
        realized = sum(closes)
        rec["reeval"] = {
            "ts": now_s,
            "fills": len(fills),
            "closes": len(closes),
            "win_rate": round(win_rate, 4),
            "realized_pnl": round(realized, 2),
        }
        reason = None
        if not fills:
            reason = "inactive_30d"
        elif len(closes) >= COPY_MIN_CLOSES_30D and (
            win_rate < COPY_MIN_WIN_RATE_30D and realized < 0
        ):
            reason = "performance_decay_30d"
        if reason:
            rec["auto_disabled"] = True
            rec["disabled_reason"] = reason
            rec["disabled_ts"] = now_s
            event(
                s, "CONSENSUS_TRADER_AUTO_DISABLED",
                trader=addr, label=meta["label"], reason=reason,
                closes=len(closes), win_rate=round(win_rate, 4),
                realized_pnl=round(realized, 2),
            )


def _candidate_consensus(ctx, side, reading):
    """Setup E candidate: direction from the pool consensus.

    Stop construction, the cost filter and the zone-gate opt-out
    mirror Setup D exactly; only the direction source and the
    recorded provenance differ.
    """
    candles = ctx["candles"]
    av = ctx["atr"]
    structure = ctx["structure"]
    if side == "LONG":
        anchor = structure["last_swing_low"] or min(
            c["l"] for c in candles[-10:]
        )
        stop_anchor = anchor - STOP_STRUCT_BUFFER_ATR * av
    else:
        anchor = structure["last_swing_high"] or max(
            c["h"] for c in candles[-10:]
        )
        stop_anchor = anchor + STOP_STRUCT_BUFFER_ATR * av

    candidate, reason = _finalize_candidate(ctx, side, "E", stop_anchor)
    if candidate is None:
        if reason and "対向ゾーン" not in reason:
            return None, reason
        candidate = _finalize_candidate_no_zone_e(ctx, side, stop_anchor)
        if candidate is None:
            return None, "コストフィルター（合意）"
    candidate["score"] = 0
    candidate["score_breakdown"] = {"consensus_signal": 0}
    ratio = (reading["long_ratio"] if side == "LONG"
             else reading["short_ratio"])
    candidate["consensus_ratio"] = round(ratio, 4)
    candidate["consensus_long_count"] = reading["long_count"]
    candidate["consensus_short_count"] = reading["short_count"]
    candidate["consensus_flat_count"] = reading["flat_count"]
    candidate["consensus_members"] = reading["members"]
    return candidate, None


def _consensus_dashboard_payload(s):
    book = s.get("consensus") or {}
    current = book.get("current") or {}
    traders = []
    for meta in _consensus_config_traders():
        rec = (book.get("traders") or {}).get(meta["address"]) or {}
        snap = rec.get("snapshot") or {}
        traders.append({
            "address": meta["address"],
            "label": meta["label"],
            "side": snap.get("side"),
            "source_entry_price": snap.get("entry_px"),
            "auto_disabled": bool(rec.get("auto_disabled")),
            "disabled_reason": rec.get("disabled_reason"),
            "reeval": rec.get("reeval"),
        })
    return {
        "enabled": bool(traders),
        "min_active": CONSENSUS_MIN_ACTIVE,
        "entry_ratio": CONSENSUS_ENTRY_RATIO,
        "exit_ratio": CONSENSUS_EXIT_RATIO,
        "min_pool": CONSENSUS_MIN_POOL,
        "long_count": current.get("long_count"),
        "short_count": current.get("short_count"),
        "flat_count": current.get("flat_count"),
        "positioned": current.get("positioned"),
        "long_ratio": current.get("long_ratio"),
        "short_ratio": current.get("short_ratio"),
        "enabled_pool": current.get("enabled_pool"),
        "valid": current.get("valid"),
        "updated_ts": current.get("ts"),
        "traders": traders,
    }


# ============================================================
# TRADER BOARD (V20.11): dashboard monitoring payload
# ============================================================
# Read-only projection of the re-evaluation caches the daily
# COPY_RECHECK machinery already maintains. The consensus pool
# book covers all ten CONSENSUS_TRADERS with BTC-only trailing-
# 30d stats and is the board's single source for closes / win
# rate / realized PnL, the current BTC side and the
# auto-disabled flag; the copy book only contributes the
# is_copy_target flag for the three Setup D traders. Ranking and
# tiers are presentation only: nothing here writes state or
# feeds back into D / E decisions, sizing or risk.

TRADER_BOARD_WINDOW_DAYS = 30  # matches the re-eval window


def _trader_board_payload(s):
    pool_book = s.get("consensus") or {}
    pool_traders = pool_book.get("traders") or {}
    copy_targets = {t["address"] for t in _copy_config_traders()}
    entries = []
    for meta in _consensus_config_traders():
        addr = meta["address"]
        rec = pool_traders.get(addr) or {}
        snap = rec.get("snapshot") or {}
        reeval = rec.get("reeval") or {}
        entries.append({
            "address": addr,
            "label": meta["label"],
            "enabled": not rec.get("auto_disabled"),
            "auto_disabled": bool(rec.get("auto_disabled")),
            "disabled_reason": rec.get("disabled_reason"),
            "is_copy_target": addr in copy_targets,
            "side": snap.get("side"),
            "source_entry_price": snap.get("entry_px"),
            "closes_30d": reeval.get("closes"),
            "win_rate_30d": reeval.get("win_rate"),
            "realized_pnl_30d": reeval.get("realized_pnl"),
            "stats_ts": reeval.get("ts"),
            "rank": None,
            "tier": None,
        })
    ranked = [e for e in entries if e["enabled"]]
    # Win rate desc; members without stats yet sink to the bottom
    # of the enabled ranking. Ties: more closes, then more PnL.
    ranked.sort(key=lambda e: (
        -(e["win_rate_30d"] if e["win_rate_30d"] is not None
          else -1.0),
        -(e["closes_30d"] or 0),
        -(e["realized_pnl_30d"] if e["realized_pnl_30d"] is not None
          else 0.0),
    ))
    n = len(ranked)
    for idx, e in enumerate(ranked):
        rank = idx + 1
        e["rank"] = rank
        if rank == n and n > 7:
            e["tier"] = "low"
        elif rank <= 7:
            e["tier"] = "kami7"
        else:
            e["tier"] = "mid"
    ordered = ranked + [e for e in entries if not e["enabled"]]
    stats_ts = [e["stats_ts"] for e in entries if e["stats_ts"]]
    return {
        "window_days": TRADER_BOARD_WINDOW_DAYS,
        "stats_source": "CONSENSUS_REEVAL_BTC_30D",
        "stats_updated_ts": max(stats_ts) if stats_ts else None,
        "traders": ordered,
    }


# ============================================================
# SHADOW MEASUREMENT (V20.9 / V20.10 / V20.13 / V20.14):
# setups G / H / I / J / K, measurement only
# ============================================================
# Round-4 watchlist signals (backtest-v4-results.md), implemented
# with the screen's exact definitions and judged prospectively.
# Setup I (V20.10) is the early-long lead window defined in the
# V20.10 changelog entry, evaluated from the live context.
# HARD ISOLATION: this section reads only the already-fetched
# closed candles (1h / 4h for G / H, 15m for I) plus the read-only
# context snapshot for I, and writes only state["shadow"]. It
# never touches the real position, equity, risk state, daily
# stats, the A-F evaluation order, or PAPER_NEVER_STOP behavior,
# and update_shadow() swallows its own errors into
# shadow["last_error"] so a shadow failure can never break the
# trading cycle.

def _empty_shadow_stats():
    return {
        "signals": 0,
        "opened": 0,
        "closed": 0,
        "exits": {"TP_1_5R": 0, "STOP": 0, "HORIZON": 0},
        "first_hit": {
            "1.0": {"hit": 0, "stop": 0, "censored": 0},
            "1.5": {"hit": 0, "stop": 0, "censored": 0},
            "2.0": {"hit": 0, "stop": 0, "censored": 0},
        },
        "total_r_gross": 0.0,
        "total_r_net": 0.0,
    }


def _new_shadow_state():
    return {
        "positions": {"G": None, "H": None, "I": None, "J": None,
                      "K": None, "L": None, "M": None},
        "ghosts": [],
        "ledger": [],
        "stats": {"G": _empty_shadow_stats(),
                  "H": _empty_shadow_stats(),
                  "I": _empty_shadow_stats(),
                  "J": _empty_shadow_stats(),
                  "K": _empty_shadow_stats(),
                  "L": _empty_shadow_stats(),
                  "M": _empty_shadow_stats()},
        "last_bar_t": {"G": 0, "H": 0, "I": 0, "J": 0, "K": 0,
                       "L": 0, "M": 0},
        "next_id": 1,
        "events": [],
        "last_error": None,
        "updated_at": None,
    }


def _shadow_event(book, kind, **extra):
    book.setdefault("events", []).append({
        "timestamp": iso_now(), "type": kind, **extra,
    })
    book["events"] = book["events"][-100:]


def _bb_series(closes, period, dev):
    """Bollinger mid/upper/lower/width aligned with closes.

    Population SD, exactly as bot.bollinger computes each window
    (and as the round-4 screen's bollinger_series does). Warmup
    entries are None. width = (upper - lower) / mid.
    """
    n = len(closes)
    mid = [None] * n
    upper = [None] * n
    lower = [None] * n
    width = [None] * n
    for j in range(period - 1, n):
        window = closes[j - period + 1:j + 1]
        m = sum(window) / period
        var = sum((x - m) ** 2 for x in window) / period
        sd = math.sqrt(max(var, 0.0))
        u = m + dev * sd
        l = m - dev * sd
        mid[j] = m
        upper[j] = u
        lower[j] = l
        width[j] = (u - l) / m if m else None
    return mid, upper, lower, width


def _shadow_signals_g(candles):
    """Setup G (round-4 F6 base rule), per-bar signals or None.

    Bar j signals when bar j-1's Bollinger width is <= every one of
    the 100 width values before it (a 100-bar-low squeeze) and bar
    j closes outside its own band. Stop distance 1.5 x ATR(14).
    """
    closes = [c["c"] for c in candles]
    atrs = atr_series(candles, 14)
    _mid, up, lo, width = _bb_series(
        closes, SHADOW_G_BB_PERIOD, SHADOW_G_BB_DEV)
    lb = SHADOW_G_SQUEEZE_LOOKBACK
    out = [None] * len(candles)
    for j in range(lb + 2, len(candles)):
        w_prev = width[j - 1]
        window = width[j - lb - 1:j - 1]
        if w_prev is None or any(w is None for w in window):
            continue
        w_min = min(window)
        if w_prev > w_min:
            continue
        a = atrs[j]
        if not a or a <= 0:
            continue
        side = None
        if closes[j] > up[j]:
            side = "LONG"
        elif closes[j] < lo[j]:
            side = "SHORT"
        if side is None:
            continue
        out[j] = {
            "side": side,
            "atr": a,
            "dist": SHADOW_G_STOP_ATR * a,
            "context": {
                "bb_width_prev": w_prev,
                "bb_width_min_lookback": w_min,
                "bb_upper": up[j],
                "bb_lower": lo[j],
                "bb_mid": _mid[j],
            },
        }
    return out


def _shadow_signals_h(candles):
    """Setup H (round-4 F2 Donchian-55 rule), per-bar signals/None.

    Bar j signals when it closes beyond the highest high / lowest
    low of the 55 bars strictly before it, with ATR(14) above its
    trailing 50-bar mean. Stop distance 1.5 x ATR(14).
    """
    closes = [c["c"] for c in candles]
    highs = [c["h"] for c in candles]
    lows = [c["l"] for c in candles]
    atrs = atr_series(candles, 14)
    n = len(candles)
    sma_n = SHADOW_H_ATR_SMA
    atr_sma = [None] * n
    for j in range(sma_n - 1, n):
        atr_sma[j] = sum(atrs[j - sma_n + 1:j + 1]) / sma_n
    ch = SHADOW_H_CHANNEL
    out = [None] * n
    for j in range(ch, n):
        a = atrs[j]
        if not a or a <= 0 or atr_sma[j] is None:
            continue
        if not a > atr_sma[j]:
            continue
        hi = max(highs[j - ch:j])
        lo = min(lows[j - ch:j])
        side = None
        if closes[j] > hi:
            side = "LONG"
        elif closes[j] < lo:
            side = "SHORT"
        if side is None:
            continue
        out[j] = {
            "side": side,
            "atr": a,
            "dist": SHADOW_H_STOP_ATR * a,
            "context": {
                "channel_high": hi,
                "channel_low": lo,
                "atr_sma50": atr_sma[j],
            },
        }
    return out


def _shadow_signal_i(ctx):
    """Setup I (V20.10): early long, from the main-cycle context.

    LONG only. Fires when the higher-timeframe picture has turned
    up but the 15m structure has NOT flipped yet -- the lead
    window the live A / F longs cannot take:
      htf_bias == "UP", trend_1h == "UP", trend_15m == "UP",
      structure bias != "UP", relative_volume >= 1.2 and the
      current (last closed 15m) price above VWAP.
    Returns a G/H-shaped signal dict, or None. Stop distance is
    1.5 x ATR(14) of the 15m candles (ctx["atr"]), as for G / H.
    """
    if not isinstance(ctx, dict):
        return None
    structure = (ctx.get("structure") or {}).get("structure")
    atr15 = f(ctx.get("atr"))
    price = f(ctx.get("price"))
    vwap = f(ctx.get("vwap"))
    relvol = f(ctx.get("relative_volume"))
    if ctx.get("htf_bias") != "UP":
        return None
    if ctx.get("trend_1h") != "UP" or ctx.get("trend_15m") != "UP":
        return None
    if structure == "UP":
        return None
    if not relvol >= SHADOW_I_MIN_RELVOL:
        return None
    if not price > vwap:
        return None
    if not atr15 > 0:
        return None
    return {
        "side": "LONG",
        "atr": atr15,
        "dist": SHADOW_I_STOP_ATR * atr15,
        "context": {
            "htf_bias": ctx.get("htf_bias"),
            "trend_1h": ctx.get("trend_1h"),
            "trend_15m": ctx.get("trend_15m"),
            "structure_bias": structure,
            "relative_volume": relvol,
            "price": price,
            "vwap": vwap,
        },
    }


def _f_exhaustion_features(ctx):
    """Exhaustion features for a TREND_DOWN F short (V20.15).

    All values come from the already-built context and its 15m
    candles; no new market data is fetched. Raw values are
    recorded on every L / M signal so threshold sensitivity can
    be reviewed later -- the pre-registered filter itself is
    fixed (see _f_filter_blocked).
    """
    candles = ctx.get("candles") or []
    price = f(ctx.get("price"))
    av = f(ctx.get("atr"))
    if len(candles) < 12 or av <= 0 or price <= 0:
        return None
    structure = ctx.get("structure") or {}
    anchor = f(structure.get("last_swing_high"))
    if not anchor:
        # Same fallback the live F uses for its stop anchor.
        anchor = max(f(c["h"]) for c in candles[-10:])
    ema9 = f(ctx.get("ema9"))
    ema21 = f(ctx.get("ema21"))
    rv = f(ctx.get("rsi"))

    bear_run = 0
    for c in reversed(candles):
        if f(c["c"]) < f(c["o"]):
            bear_run += 1
        else:
            break

    low12 = min(f(c["l"]) for c in candles[-12:])
    last = candles[-1]
    bar_range = f(last["h"]) - f(last["l"])
    lower_wick = (
        (min(f(last["o"]), f(last["c"])) - f(last["l"])) / bar_range
        if bar_range > 0 else 0.0
    )
    closes = [f(c["c"]) for c in candles]
    rsi_3ago = rsi(closes[:-3]) if len(closes) >= 18 else None
    rebound = bool(
        f(last["c"]) > f(last["o"])
        or lower_wick >= SHADOW_M_LOWER_WICK_RATIO
        or (rsi_3ago is not None and rv > rsi_3ago)
    )
    return {
        "anchor_atr": (anchor - price) / av,
        "ema21_dist_atr": abs(price - ema21) / av,
        "ema_gap_atr": (ema9 - ema21) / av,
        "rsi": rv,
        "bear_run": bear_run,
        "low_dist_atr": (price - low12) / av,
        "lower_wick_ratio": lower_wick,
        "rebound": rebound,
    }


def _f_filter_blocked(feat):
    """Pre-registered exhaustion filter (V20.15). Returns the
    list of tripped condition names; non-empty means setup M
    skips the entry. Thresholds are general levels fixed before
    measurement started -- never tuned on the forward sample."""
    blocked = []
    if feat["ema21_dist_atr"] >= SHADOW_M_EMA21_DIST_ATR:
        blocked.append("ema21_dist")
    if feat["rsi"] <= SHADOW_M_RSI_MAX:
        blocked.append("rsi")
    if feat["bear_run"] >= SHADOW_M_BEAR_RUN:
        blocked.append("bear_run")
    if feat["low_dist_atr"] <= SHADOW_M_LOW_DIST_ATR:
        blocked.append("near_low")
    if feat["rebound"]:
        blocked.append("rebound")
    return blocked


def _shadow_signal_l(ctx):
    """Setup L (V20.15): exact replica of the live F short in
    TREND_DOWN, as a shadow signal.

    The signal decision reuses the live _candidate_f itself, so
    the replica cannot drift from the main bot. The stop distance
    is the candidate's structural risk_distance (not an ATR
    multiple). HIGH_VOLATILITY down-moves are out of scope.
    """
    if not isinstance(ctx, dict):
        return None
    if ctx.get("regime") != "TREND_DOWN":
        return None
    candidate, _reason = _candidate_f(ctx, "SHORT")
    if candidate is None:
        return None
    feat = _f_exhaustion_features(ctx)
    if feat is None:
        return None
    blocked = _f_filter_blocked(feat)
    context = dict(feat)
    context.update({
        "score": candidate.get("score"),
        "filter_would_block": bool(blocked),
        "filter_blocked_by": blocked,
        "rule": "F_TREND_DOWN_SHORT_REPLICA_V20_15",
    })
    return {
        "side": "SHORT",
        "atr": f(ctx.get("atr")),
        "dist": f(candidate["risk_distance"]),
        "context": context,
    }


def _shadow_signal_m(ctx):
    """Setup M (V20.15): setup L plus the exhaustion filter.

    Fires only when L fires and the pre-registered filter does
    not block. The live F is never filtered; this is a shadow
    comparison only (judged at L closed >= 40 and M closed
    >= 20, per the pre-registered plan).
    """
    sig = _shadow_signal_l(ctx)
    if sig is None:
        return None
    if sig["context"]["filter_would_block"]:
        return None
    sig = dict(sig)
    sig["context"] = dict(sig["context"])
    sig["context"]["rule"] = (
        "F_TREND_DOWN_SHORT_EXHAUSTION_FILTER_V20_15"
    )
    return sig


def _shadow_signals_j(candles):
    """Setup J (V20.13): failed-breakdown reclaim long, per-bar.

    LONG only, on the 15m candles. A confirmed fractal swing low
    L (swing_points with k=3, the market_structure definition;
    the swing at index s is confirmed once bar s+3 exists) is
    the reference level. Bar j fires when ALL of these hold:

      * some bar u in [s+3, j-1] is the FIRST bar after
        confirmation whose low trades below L (the undercut),
        and at least one close in [s+3, u) was above L (the
        level genuinely held as support into the break);
      * every close in [u, j-1] is <= L (bar j is the first
        reclaim close, not a late echo of one);
      * j - u <= SHADOW_J_RECLAIM_BARS (reclaim within 2h);
      * bar j closes above L;
      * bar j's volume >= SHADOW_J_MIN_RELVOL x the mean volume
        of the prior SHADOW_J_VOL_PERIOD bars.

    Each swing low fires at most once across the whole series
    (the scan is deterministic, so recomputation over the full
    candle array on every cycle reproduces the same series).
    Stop distance is 1.5 x ATR(14) of the 15m candles, as for I.
    """
    n = len(candles)
    closes = [c["c"] for c in candles]
    lows = [c["l"] for c in candles]
    vols = [c["v"] for c in candles]
    atrs = atr_series(candles, 14)
    swings = swing_points(
        candles, k=SHADOW_J_SWING_K, lookback=max(n, 1))
    swing_lows = [s for s in swings if s["kind"] == "LOW"]
    vp = SHADOW_J_VOL_PERIOD
    out = [None] * n
    used_swings = set()
    for j in range(n):
        a = atrs[j]
        if not a or a <= 0 or j < vp:
            continue
        mean_v = sum(vols[j - vp:j]) / vp
        if mean_v <= 0:
            continue
        relvol = vols[j] / mean_v
        if relvol < SHADOW_J_MIN_RELVOL:
            continue
        for s in swing_lows:
            si = s["index"]
            if si in used_swings:
                continue
            confirm = si + SHADOW_J_SWING_K
            if confirm > j:
                continue
            level = f(s["price"])
            if not closes[j] > level:
                continue
            undercut = None
            for t in range(confirm, j):
                if lows[t] < level:
                    undercut = t
                    break
            if undercut is None:
                continue
            if j - undercut > SHADOW_J_RECLAIM_BARS:
                continue
            if undercut > confirm and not any(
                    closes[t] > level
                    for t in range(confirm, undercut)):
                continue
            if any(closes[t] > level
                   for t in range(undercut, j)):
                continue
            out[j] = {
                "side": "LONG",
                "atr": a,
                "dist": SHADOW_J_STOP_ATR * a,
                "context": {
                    "swing_low": level,
                    "swing_low_t": i(s["t"]),
                    "undercut_bar_t": i(candles[undercut]["t"]),
                    "undercut_low": lows[undercut],
                    "bars_to_reclaim": j - undercut,
                    "relative_volume": relvol,
                },
            }
            used_swings.add(si)
            break
    return out


def _shadow_signals_k(candles):
    """Setup K (V20.14): failed-breakout reclaim short, per-bar.

    SHORT only, on the 15m candles -- the exact mirror of
    setup J. A confirmed fractal swing high H (swing_points
    with k=3, the market_structure definition; the swing at
    index s is confirmed once bar s+3 exists) is the reference
    level. Bar j fires when ALL of these hold:

      * some bar u in [s+3, j-1] is the FIRST bar after
        confirmation whose high trades above H (the breakout),
        and at least one close in [s+3, u) was below H (the
        level genuinely held as resistance into the break);
      * every close in [u, j-1] is >= H (bar j is the first
        close back below H, not a late echo of one);
      * j - u <= SHADOW_K_RECLAIM_BARS (rejection within 2h);
      * bar j closes below H;
      * bar j's volume >= SHADOW_K_MIN_RELVOL x the mean volume
        of the prior SHADOW_K_VOL_PERIOD bars.

    Each swing high fires at most once across the whole series
    (the scan is deterministic, so recomputation over the full
    candle array on every cycle reproduces the same series).
    Stop distance is 1.5 x ATR(14) of the 15m candles, as for
    J; _shadow_open applies the SHORT sign, so the stop sits
    above the entry and the +1.5R take-profit below it.
    """
    n = len(candles)
    closes = [c["c"] for c in candles]
    highs = [c["h"] for c in candles]
    vols = [c["v"] for c in candles]
    atrs = atr_series(candles, 14)
    swings = swing_points(
        candles, k=SHADOW_K_SWING_K, lookback=max(n, 1))
    swing_highs = [s for s in swings if s["kind"] == "HIGH"]
    vp = SHADOW_K_VOL_PERIOD
    out = [None] * n
    used_swings = set()
    for j in range(n):
        a = atrs[j]
        if not a or a <= 0 or j < vp:
            continue
        mean_v = sum(vols[j - vp:j]) / vp
        if mean_v <= 0:
            continue
        relvol = vols[j] / mean_v
        if relvol < SHADOW_K_MIN_RELVOL:
            continue
        for s in swing_highs:
            si = s["index"]
            if si in used_swings:
                continue
            confirm = si + SHADOW_K_SWING_K
            if confirm > j:
                continue
            level = f(s["price"])
            if not closes[j] < level:
                continue
            breakout = None
            for t in range(confirm, j):
                if highs[t] > level:
                    breakout = t
                    break
            if breakout is None:
                continue
            if j - breakout > SHADOW_K_RECLAIM_BARS:
                continue
            if breakout > confirm and not any(
                    closes[t] < level
                    for t in range(confirm, breakout)):
                continue
            if any(closes[t] < level
                   for t in range(breakout, j)):
                continue
            out[j] = {
                "side": "SHORT",
                "atr": a,
                "dist": SHADOW_K_STOP_ATR * a,
                "context": {
                    "swing_high": level,
                    "swing_high_t": i(s["t"]),
                    "breakout_bar_t": i(candles[breakout]["t"]),
                    "breakout_high": highs[breakout],
                    "bars_to_reclaim": j - breakout,
                    "relative_volume": relvol,
                },
            }
            used_swings.add(si)
            break
    return out


def _shadow_open(book, setup, candle, sig, tf_ms):
    entry = f(candle["c"])
    dist = f(sig["dist"])
    sign = 1.0 if sig["side"] == "LONG" else -1.0
    pos = {
        "id": i(book.get("next_id"), 1),
        "setup": setup,
        "side": sig["side"],
        "entry_bar_t": i(candle["t"]),
        "entry_time": iso_of((i(candle["t"]) + tf_ms) // 1000),
        "entry_price": entry,
        "atr": f(sig["atr"]),
        "risk_distance": dist,
        "stop_price": entry - sign * dist,
        "tp_price": entry + sign * SHADOW_TP_R * dist,
        "mfe_r": 0.0,
        "mae_r": 0.0,
        "bars_held": 0,
        "first_hit": {"1.0": None, "1.5": None, "2.0": None},
        "context": sig.get("context") or {},
        "origin_build": BUILD,
    }
    book["next_id"] = i(book.get("next_id"), 1) + 1
    book["positions"][setup] = pos
    stats = book["stats"][setup]
    stats["signals"] += 1
    stats["opened"] += 1
    _shadow_event(
        book, "SHADOW_OPEN", setup=setup, side=pos["side"],
        entry_price=entry, risk_distance=dist,
        entry_time=pos["entry_time"],
    )
    return pos


def _shadow_close(book, setup, pos, candle, reason, exit_price,
                  tf_ms):
    dist = f(pos["risk_distance"])
    entry = f(pos["entry_price"])
    sign = 1.0 if pos["side"] == "LONG" else -1.0
    gross_r = sign * (exit_price - entry) / dist if dist > 0 else 0.0
    cost_r = ROUND_TRIP_COST_RATE * entry / dist if dist > 0 else 0.0
    rec = {
        "id": pos["id"],
        "setup": setup,
        "side": pos["side"],
        "entry_time": pos["entry_time"],
        "entry_bar_t": pos["entry_bar_t"],
        "entry_price": entry,
        "atr": pos["atr"],
        "risk_distance": dist,
        "stop_price": pos["stop_price"],
        "tp_price": pos["tp_price"],
        "exit_time": iso_of((i(candle["t"]) + tf_ms) // 1000),
        "exit_bar_t": i(candle["t"]),
        "exit_price": exit_price,
        "exit_reason": reason,
        "gross_r": gross_r,
        "cost_r": cost_r,
        "net_r": gross_r - cost_r,
        "mfe_r": pos["mfe_r"],
        "mae_r": pos["mae_r"],
        "bars_held": pos["bars_held"],
        "first_hit": dict(pos["first_hit"]),
        "context": pos.get("context") or {},
        "origin_build": pos.get("origin_build", BUILD),
    }
    book["ledger"].append(rec)
    book["ledger"] = book["ledger"][-SHADOW_LEDGER_LIMIT:]
    stats = book["stats"][setup]
    stats["closed"] += 1
    stats["exits"][reason] = stats["exits"].get(reason, 0) + 1
    stats["total_r_gross"] += gross_r
    stats["total_r_net"] += rec["net_r"]
    for th in ("1.0", "1.5", "2.0"):
        v = pos["first_hit"].get(th)
        if v is not None:
            stats["first_hit"][th][v] += 1
    book["positions"][setup] = None
    # A TP close can leave the +2R first-hit unresolved; keep
    # walking a ghost until it resolves or the horizon ends, so
    # the ledger stays comparable with the round-4 screen.
    if pos["first_hit"].get("2.0") is None:
        book["ghosts"].append({
            "setup": setup,
            "ledger_id": pos["id"],
            "side": pos["side"],
            "entry_price": entry,
            "risk_distance": dist,
            "stop_price": pos["stop_price"],
            "bars_done": pos["bars_held"],
        })
    _shadow_event(
        book, "SHADOW_CLOSE", setup=setup, side=pos["side"],
        reason=reason, gross_r=round(gross_r, 4),
        exit_time=rec["exit_time"],
    )
    return rec


def _shadow_walk_bar(book, setup, pos, candle, horizon_bars, tf_ms):
    """Advance one open shadow position by one closed bar.

    Pessimistic intrabar, exactly as the round-4 screen: a bar
    that touches the stop resolves every pending threshold as
    "stop" before any favorable touch counts. Returns the ledger
    record if the position closed on this bar, else None.
    """
    dist = f(pos["risk_distance"])
    entry = f(pos["entry_price"])
    long_side = pos["side"] == "LONG"
    fav = f(candle["h"]) if long_side else f(candle["l"])
    adv = f(candle["l"]) if long_side else f(candle["h"])
    sign = 1.0 if long_side else -1.0

    pos["mfe_r"] = max(pos["mfe_r"], sign * (fav - entry) / dist)
    pos["mae_r"] = max(pos["mae_r"], -sign * (adv - entry) / dist)
    pos["bars_held"] += 1

    stop_touched = (
        adv <= pos["stop_price"] if long_side
        else adv >= pos["stop_price"]
    )
    if stop_touched:
        for th in ("1.0", "1.5", "2.0"):
            if pos["first_hit"][th] is None:
                pos["first_hit"][th] = "stop"
        return _shadow_close(
            book, setup, pos, candle, "STOP", pos["stop_price"],
            tf_ms)

    for th, mult in (("1.0", 1.0), ("1.5", 1.5), ("2.0", 2.0)):
        if pos["first_hit"][th] is not None:
            continue
        level = entry + sign * mult * dist
        if (long_side and fav >= level) or \
                (not long_side and fav <= level):
            pos["first_hit"][th] = "hit"

    if pos["first_hit"]["1.5"] == "hit":
        return _shadow_close(
            book, setup, pos, candle, "TP_1_5R", pos["tp_price"],
            tf_ms)

    if pos["bars_held"] >= horizon_bars:
        for th in ("1.0", "1.5", "2.0"):
            if pos["first_hit"][th] is None:
                pos["first_hit"][th] = "censored"
        return _shadow_close(
            book, setup, pos, candle, "HORIZON", f(candle["c"]),
            tf_ms)
    return None


def _shadow_walk_ghost(book, ghost, candle, horizon_bars):
    """Resolve a TP-closed trade's pending +2R first-hit."""
    dist = f(ghost["risk_distance"])
    entry = f(ghost["entry_price"])
    long_side = ghost["side"] == "LONG"
    fav = f(candle["h"]) if long_side else f(candle["l"])
    adv = f(candle["l"]) if long_side else f(candle["h"])
    ghost["bars_done"] += 1

    outcome = None
    stop_touched = (
        adv <= ghost["stop_price"] if long_side
        else adv >= ghost["stop_price"]
    )
    if stop_touched:
        outcome = "stop"
    else:
        level = entry + (1.0 if long_side else -1.0) * 2.0 * dist
        if (long_side and fav >= level) or \
                (not long_side and fav <= level):
            outcome = "hit"
        elif ghost["bars_done"] >= horizon_bars:
            outcome = "censored"
    if outcome is None:
        return
    for rec in book["ledger"]:
        if rec.get("id") == ghost["ledger_id"] and \
                rec.get("setup") == ghost["setup"]:
            rec["first_hit"]["2.0"] = outcome
            break
    stats = book["stats"][ghost["setup"]]
    stats["first_hit"]["2.0"][outcome] += 1
    book["ghosts"].remove(ghost)


def _shadow_process_setup(book, setup, candles, tf_ms, horizon_bars,
                          signals):
    """Process newly closed bars in order: walk the open shadow
    position (and ghosts) first, then evaluate the entry signal.

    Occupancy replicates the round-4 screen exactly: the screen's
    free_from = entry_bar + binary_offset (binary_offset is
    0-based from the first walked bar), so after a TP / STOP
    resolution the resolution bar itself is already eligible for
    a new entry at its close, while after a horizon (censored)
    resolution the next entry comes one bar later.
    """
    last_t = i((book.get("last_bar_t") or {}).get(setup))
    for j, candle in enumerate(candles):
        t = i(candle.get("t"))
        if t <= 0 or t <= last_t:
            continue
        for ghost in list(book.get("ghosts") or []):
            if ghost.get("setup") == setup:
                _shadow_walk_ghost(book, ghost, candle, horizon_bars)
        pos = (book.get("positions") or {}).get(setup)
        may_enter = pos is None
        if pos is not None:
            rec = _shadow_walk_bar(
                book, setup, pos, candle, horizon_bars, tf_ms)
            if rec is not None and rec["exit_reason"] != "HORIZON":
                may_enter = True
        if may_enter:
            sig = signals[j] if j < len(signals) else None
            if sig:
                _shadow_open(book, setup, candle, sig, tf_ms)
        last_t = t
    book["last_bar_t"][setup] = last_t


def update_shadow(s, c1, c4, c15=None, ctx=None):
    """Advance shadow measurement: G (1h), H (4h), I / J / K (15m).

    Reads only the closed candles main() already fetched, plus
    the read-only context snapshot for setup I; writes only
    state["shadow"]. Fully guarded: any failure is recorded
    in shadow["last_error"] and never propagates.
    """
    if not SHADOW_ENABLED:
        return None
    book = s.get("shadow")
    if not isinstance(book, dict):
        book = _new_shadow_state()
        s["shadow"] = book
    for key, value in _new_shadow_state().items():
        if key not in book:
            book[key] = value
    # Sub-key backfill for setups added after the book was created
    # (V20.15: L / M). Existing setups' stats / ledger are untouched.
    for _setup in ("G", "H", "I", "J", "K", "L", "M"):
        book["positions"].setdefault(_setup, None)
        book["stats"].setdefault(_setup, _empty_shadow_stats())
        book["last_bar_t"].setdefault(_setup, 0)
    summary = {}
    plan = (
        ("G", c1, 3_600_000, SHADOW_HORIZON_BARS_G,
         _shadow_signals_g),
        ("H", c4, 14_400_000, SHADOW_HORIZON_BARS_H,
         _shadow_signals_h),
    )
    for setup, candles, tf_ms, horizon_bars, sigfn in plan:
        try:
            if candles and len(candles) >= 35:
                signals = sigfn(candles)
                _shadow_process_setup(
                    book, setup, candles, tf_ms, horizon_bars,
                    signals)
            stats = book["stats"][setup]
            summary[setup] = {
                "open": book["positions"].get(setup) is not None,
                "closed": stats["closed"],
                "signals": stats["signals"],
            }
        except Exception as exc:  # shadow must never break the cycle
            book["last_error"] = f"{type(exc).__name__}: {exc}"
            summary[setup] = {"error": book["last_error"]}
    # Setup I rides the same walk/open machinery as G / H on the
    # 15m bars; its signal is a single-cycle snapshot, so at most
    # the latest closed bar can carry one (attached only when the
    # context conditions fire this cycle).
    try:
        if c15 and len(c15) >= 35:
            signals_i = [None] * len(c15)
            sig_i = _shadow_signal_i(ctx)
            if sig_i:
                signals_i[-1] = sig_i
            _shadow_process_setup(
                book, "I", c15, 900_000, SHADOW_HORIZON_BARS_I,
                signals_i)
        stats = book["stats"]["I"]
        summary["I"] = {
            "open": book["positions"].get("I") is not None,
            "closed": stats["closed"],
            "signals": stats["signals"],
        }
    except Exception as exc:  # shadow must never break the cycle
        book["last_error"] = f"{type(exc).__name__}: {exc}"
        summary["I"] = {"error": book["last_error"]}
    # Setup J is a per-bar signal series on the 15m candles
    # (like G / H): _shadow_process_setup walks every newly
    # closed bar in order, so a reclaim is measured even when
    # Actions runs are sparse.
    try:
        if c15 and len(c15) >= 35:
            signals_j = _shadow_signals_j(c15)
            _shadow_process_setup(
                book, "J", c15, 900_000, SHADOW_HORIZON_BARS_J,
                signals_j)
        stats = book["stats"]["J"]
        summary["J"] = {
            "open": book["positions"].get("J") is not None,
            "closed": stats["closed"],
            "signals": stats["signals"],
        }
    except Exception as exc:  # shadow must never break the cycle
        book["last_error"] = f"{type(exc).__name__}: {exc}"
        summary["J"] = {"error": book["last_error"]}
    # Setup K is the mirror of J (failed-breakout reclaim
    # short): same per-bar series treatment on the 15m candles.
    try:
        if c15 and len(c15) >= 35:
            signals_k = _shadow_signals_k(c15)
            _shadow_process_setup(
                book, "K", c15, 900_000, SHADOW_HORIZON_BARS_K,
                signals_k)
        stats = book["stats"]["K"]
        summary["K"] = {
            "open": book["positions"].get("K") is not None,
            "closed": stats["closed"],
            "signals": stats["signals"],
        }
    except Exception as exc:  # shadow must never break the cycle
        book["last_error"] = f"{type(exc).__name__}: {exc}"
        summary["K"] = {"error": book["last_error"]}
    # Setups L / M ride the same walk/open machinery as setup I
    # (ctx snapshot on the 15m bars): at most the latest closed
    # bar can carry a signal.
    for setup, sigfn, horizon in (
        ("L", _shadow_signal_l, SHADOW_HORIZON_BARS_L),
        ("M", _shadow_signal_m, SHADOW_HORIZON_BARS_M),
    ):
        try:
            if c15 and len(c15) >= 35:
                signals_x = [None] * len(c15)
                sig_x = sigfn(ctx)
                if sig_x:
                    signals_x[-1] = sig_x
                _shadow_process_setup(
                    book, setup, c15, 900_000, horizon,
                    signals_x)
            stats = book["stats"][setup]
            summary[setup] = {
                "open": book["positions"].get(setup) is not None,
                "closed": stats["closed"],
                "signals": stats["signals"],
            }
        except Exception as exc:  # shadow must never break the cycle
            book["last_error"] = f"{type(exc).__name__}: {exc}"
            summary[setup] = {"error": book["last_error"]}
    book["updated_at"] = iso_now()
    return summary


def _shadow_dashboard_payload(s):
    book = s.get("shadow") or {}
    setups = {}
    for setup, rule in (
        ("G", "SQUEEZE_BREAKOUT_1H_ROUND4_F6"),
        ("H", "DONCHIAN55_4H_ROUND4_F2"),
        ("I", "EARLY_LONG_15M_V20_10"),
        ("J", "FAILED_BREAKDOWN_RECLAIM_LONG_15M_V20_13"),
        ("K", "FAILED_BREAKOUT_RECLAIM_SHORT_15M_V20_14"),
        ("L", "F_TREND_DOWN_SHORT_REPLICA_V20_15"),
        ("M", "F_TREND_DOWN_SHORT_EXHAUSTION_FILTER_V20_15"),
    ):
        stats = (book.get("stats") or {}).get(setup) \
            or _empty_shadow_stats()
        fh15 = (stats.get("first_hit") or {}).get("1.5") or {}
        resolved15 = i(fh15.get("hit")) + i(fh15.get("stop"))
        setups[setup] = {
            "rule": rule,
            "measurement_only": True,
            "open_position": (book.get("positions") or {}).get(setup),
            "signals": i(stats.get("signals")),
            "opened": i(stats.get("opened")),
            "closed": i(stats.get("closed")),
            "exits": stats.get("exits"),
            "first_hit": stats.get("first_hit"),
            "first_hit_rate_1_5r": (
                i(fh15.get("hit")) / resolved15 if resolved15 else None
            ),
            "total_r_gross": stats.get("total_r_gross"),
            "total_r_net": stats.get("total_r_net"),
        }
    return {
        "enabled": SHADOW_ENABLED,
        "measurement_only": True,
        "note": "シャドー測定専用（V20.9 G/H、V20.10 I、V20.13 J、V20.14 K、V20.15 L/M）: "
                "実ポジション・資産・リスク管理には一切影響しません",
        "setups": setups,
        "recent_ledger": (book.get("ledger") or [])[-20:],
        "last_error": book.get("last_error"),
        "updated_at": book.get("updated_at"),
    }


# ============================================================
# POSITION ACCOUNTING
# ============================================================

def unrealized(pos, price):
    if not pos:
        return 0.0

    quantity = f(pos.get("quantity"))
    entry = f(pos.get("entry_price"))

    if pos.get("side") == "LONG":
        return (price - entry) * quantity

    return (entry - price) * quantity


def unrealized_net(pos, price):
    """Unrealized PnL net of the estimated cost of closing now."""
    if not pos:
        return 0.0
    gross = unrealized(pos, price)
    exit_cost = abs(f(pos.get("quantity")) * price) * (
        FEE_RATE + SLIPPAGE_RATE
    )
    return gross - exit_cost


def size_position(equity, entry, stop, risk_fraction):
    """Risk-budget sizing with the 25-50% margin band clamp (V20.21).

    Quantity is first decided from the risk budget
    (risk_budget / (stop distance + round-trip cost per unit)),
    then clamped so allocated margin (notional / LEVERAGE) lands
    inside [MIN_MARGIN_FRACTION, MAX_MARGIN_FRACTION] of equity:
    capped at the ceiling, then raised to the floor (raised_min).
    Effective risk can therefore exceed the nominal risk_fraction;
    clamp_action, effective_risk_pct and margin_pct record it.
    """
    distance = abs(entry - stop)
    risk_budget = max(0.0, equity) * risk_fraction

    estimated_cost_per_unit = distance + entry * ROUND_TRIP_COST_RATE

    if equity <= 0 or distance <= 0 or estimated_cost_per_unit <= 0:
        return None

    risk_quantity = risk_budget / estimated_cost_per_unit
    if risk_quantity <= 0:
        return None

    max_margin_quantity = (
        equity * MAX_MARGIN_FRACTION * LEVERAGE / entry
    )
    min_margin_quantity = (
        equity * MIN_MARGIN_FRACTION * LEVERAGE / entry
    )

    # V20.21: clamp the final margin into the 25%-50% equity band.
    quantity = min(risk_quantity, max_margin_quantity)
    quantity = max(quantity, min_margin_quantity)

    if quantity <= 0:
        return None

    notional = quantity * entry
    margin_used = notional / LEVERAGE
    sl_distance_pct = distance / entry
    planned_risk = quantity * estimated_cost_per_unit

    if quantity > risk_quantity:
        clamp_action = "raised_min"
    elif quantity < risk_quantity:
        clamp_action = "capped_max"
    else:
        clamp_action = "none"

    return {
        "quantity": quantity,
        "margin_used": margin_used,
        "margin_required_usd": margin_used,
        "margin_pct": margin_used / equity * 100,
        "notional": notional,
        "planned_risk": planned_risk,
        "effective_risk_pct": planned_risk / equity * 100,
        "risk_budget_usd": risk_budget,
        "risk_quantity_pre_clamp": risk_quantity,
        "clamp_action": clamp_action,
        "cost_per_unit": estimated_cost_per_unit,
        "distance": distance,
        "cost_rate_part": entry * ROUND_TRIP_COST_RATE,
        "sl_distance_pct": sl_distance_pct,
        "est_cost_r": ROUND_TRIP_COST_RATE / sl_distance_pct,
        "liquidation_distance_pct": (
            1.0 / LEVERAGE - MAINTENANCE_MARGIN_RATE
        ),
    }

def apply_funding(s, funding, now_s=None):
    """
    Approximate paper funding cost using the current funding rate.
    Hyperliquid funding is paid hourly. This estimate assumes the
    current rate applies throughout elapsed time; historical rates
    are not reconstructed, so this is an approximation.
    """
    pos = s.get("position")
    if not pos:
        return

    current_time = int(now_s) if now_s is not None else now_ts()
    last_time = i(pos.get("last_funding_ts"), current_time)

    elapsed = max(0, current_time - last_time)
    if elapsed < 60:
        return

    hours = elapsed / 3600.0
    notional = abs(f(pos.get("quantity")) * f(pos.get("entry_price")))

    # Positive funding: longs pay, shorts receive.
    if pos.get("side") == "LONG":
        cash_effect = -notional * funding * hours
    else:
        cash_effect = notional * funding * hours

    s["equity"] += cash_effect
    pos["funding_pnl"] = f(pos.get("funding_pnl")) + cash_effect
    pos["last_funding_ts"] = current_time

    if abs(cash_effect) > 0.000001:
        event(
            s,
            "PAPER_FUNDING_ESTIMATE",
            amount=round(cash_effect, 8),
            hours=round(hours, 4),
        )


def _consensus_exit_snapshot(s, pos):
    """Latest consensus summary for an E trade record (or None)."""
    if pos.get("setup") != "E":
        return None
    cur = (s.get("consensus") or {}).get("current") or {}
    if not cur:
        return None
    return {
        "ts": cur.get("ts"),
        "long_count": cur.get("long_count"),
        "short_count": cur.get("short_count"),
        "flat_count": cur.get("flat_count"),
        "long_ratio": cur.get("long_ratio"),
        "short_ratio": cur.get("short_ratio"),
    }


def close_position(s, price, reason, fraction=1.0, extra_slippage=0.0,
                   now_s=None):
    """Close `fraction` of the current quantity at `price` (pre-slippage).

    Records are complete: build, origin build, setup, regime, score
    breakdown, entry/stop/targets, planned risk, effective risk pct,
    MFE/MAE, fees, funding, exit reason and R multiple are all saved.
    Round-trip aggregates (win/loss, consecutive losses, daily stop
    count, per-setup / per-regime stats) update on the final close.
    """
    pos = s.get("position")
    if not pos:
        return False

    fraction = clamp(fraction, 0.0, 1.0)
    if fraction <= 0:
        return False

    old_quantity = f(pos.get("quantity"))
    if old_quantity <= 0:
        s["position"] = None
        return False

    ts_now = int(now_s) if now_s is not None else now_ts()

    quantity = old_quantity * fraction
    side = pos["side"]
    entry = f(pos.get("entry_price"))

    # Simulate worse execution on exit.
    slip = SLIPPAGE_RATE + max(0.0, extra_slippage)
    exit_price = (
        price * (1 - slip)
        if side == "LONG"
        else price * (1 + slip)
    )

    gross = (
        (exit_price - entry) * quantity
        if side == "LONG"
        else (entry - exit_price) * quantity
    )

    exit_fee = abs(exit_price * quantity) * FEE_RATE
    entry_fee_allocated = f(pos.get("entry_fee")) * fraction
    funding_allocated = f(pos.get("funding_pnl")) * fraction

    net = (
        gross
        - entry_fee_allocated
        - exit_fee
        + funding_allocated
    )

    # Entry fee was already deducted when the position opened.
    # Funding cash effects were already applied when accrued.
    s["equity"] += gross - exit_fee
    s["realized_pnl"] += net

    qty_initial = max(f(pos.get("qty_initial"), old_quantity), 1e-12)
    closed_fraction_of_initial = quantity / qty_initial
    risk_slice = f(pos.get("risk_usd_initial")) * closed_fraction_of_initial
    r_multiple = (net / risk_slice) if risk_slice > 0 else 0.0
    entry_equity = f(pos.get("entry_equity")) or s["equity"]
    effective_risk_pct = (
        risk_slice / entry_equity * 100 if entry_equity > 0 else 0.0
    )

    pos["acc_net_pnl"] = f(pos.get("acc_net_pnl")) + net
    pos["acc_fees"] = f(pos.get("acc_fees")) + exit_fee
    pos["acc_funding"] = f(pos.get("acc_funding")) + funding_allocated
    pos["acc_r"] = f(pos.get("acc_r")) + r_multiple

    trade = {
        "side": side,
        "direction": side,
        "entry_price": entry,
        "exit_price": exit_price,
        "quantity": quantity,
        "leverage": pos.get("leverage", LEVERAGE),
        "margin_used": f(pos.get("margin_used")) * fraction,
        "entry_time": pos.get("entry_time"),
        "exit_time": iso_of(ts_now),
        "exit_timestamp": ts_now,
        "gross_pnl": gross,
        "entry_fee": entry_fee_allocated,
        "exit_fee": exit_fee,
        "fees": entry_fee_allocated + exit_fee,
        "funding_pnl": funding_allocated,
        "net_pnl": net,
        "pnl": net,
        "reason": reason,
        "exit_reason": reason,
        "partial": fraction < 0.999999,
        "build": BUILD,
        "origin_build": pos.get("origin_build", BUILD),
        "setup": pos.get("setup", "UNKNOWN"),
        "regime": pos.get("regime", "UNKNOWN"),
        "score": pos.get("score"),
        "score_breakdown": pos.get("score_breakdown", {}),
        "initial_stop_price": f(pos.get("initial_stop_price")),
        "stop_price_at_exit": f(pos.get("stop_price")),
        "targets": pos.get("targets", {}),
        "planned_risk": risk_slice,
        "effective_risk_pct": effective_risk_pct,
        "risk_distance": f(pos.get("risk_distance")),
        "mfe_r": f(pos.get("mfe_r")),
        "mae_r": f(pos.get("mae_r")),
        "r_multiple": r_multiple,
        "zone_room_r": pos.get("zone_room_r"),
        "entry_rsi": pos.get("entry_rsi"),
        "atr_percentile": pos.get("atr_percentile"),
        "event_spanned": bool(pos.get("event_spanned")),
        "event_spanned_names": pos.get("event_spanned_names", []),
        "entry_event_within_24h": pos.get("entry_event_within_24h"),
        "entry_event_upcoming_24h": pos.get("entry_event_upcoming_24h"),
        "entry_event_name": pos.get("entry_event_name"),
        "tp1_taken": bool(pos.get("tp1_taken")),
        "tp2_taken": bool(pos.get("tp2_taken")),
        "tp_stage": max(
            2 if pos.get("tp2_taken")
            else 1 if pos.get("tp1_taken") else 0,
            2 if reason == "PARTIAL_TAKE_PROFIT_2"
            else 1 if reason == "PARTIAL_TAKE_PROFIT_1" else 0,
        ),
        "hold_extensions": i(pos.get("hold_extensions")),
        "trend_flip": bool(pos.get("trend_flip_exit"))
                      or reason == "TREND_FLIP",
        "runner_floor_active": bool(pos.get("runner_floor_active")),
        "source_trader": pos.get("source_trader"),
        "source_trader_label": pos.get("source_trader_label"),
        "source_entry_price": pos.get("source_entry_price"),
        "copy_source_event_ts": pos.get("copy_source_event_ts"),
        "copy_detection_lag_seconds": pos.get(
            "copy_detection_lag_seconds"
        ),
        "consensus_ratio": pos.get("consensus_ratio"),
        "consensus_long_count": pos.get("consensus_long_count"),
        "consensus_short_count": pos.get("consensus_short_count"),
        "consensus_flat_count": pos.get("consensus_flat_count"),
        "consensus_members": pos.get("consensus_members"),
        "consensus_at_exit": _consensus_exit_snapshot(s, pos),
        "sizing": pos.get("sizing"),
    }

    s["trades"].append(trade)
    s["trades"] = s["trades"][-TRADE_LIMIT:]

    event(
        s,
        "POSITION_PARTIALLY_CLOSED" if fraction < 0.999999
        else "POSITION_CLOSED",
        side=side,
        reason=reason,
        net_pnl=net,
        fraction=fraction,
        setup=trade["setup"],
        r_multiple=round(r_multiple, 4),
    )

    if fraction >= 0.999999:
        total_net = f(pos.get("acc_net_pnl"))
        total_r = f(pos.get("acc_r"))

        _update_stats(
            s["stats_by_setup"], pos.get("setup"), pos, total_net, total_r
        )
        _update_stats(
            s["stats_by_regime"], pos.get("regime"), pos, total_net, total_r
        )

        # V20.15 measurement: risk-cap shadow attribution and the
        # Stage 0 W2 window counters (inert while W2 is not started).
        _risk_shadow_record_close(s, total_net, total_r)
        _stage0_record_close(s, total_net)

        if total_net < 0:
            s["consecutive_losses"] = i(s.get("consecutive_losses")) + 1
            if pos.get("saw_stop_loss"):
                s["daily_stop_count"] = i(s.get("daily_stop_count")) + 1
            if s["consecutive_losses"] >= MAX_CONSECUTIVE_LOSSES:
                s["next_risk_multiplier"] = 0.5
                if PAPER_NEVER_STOP:
                    if s["consecutive_losses"] == MAX_CONSECUTIVE_LOSSES:
                        event(
                            s,
                            "CONSECUTIVE_LOSS_ALERT",
                            losses=s["consecutive_losses"],
                        )
                else:
                    s["consecutive_lock_until"] = (
                        ts_now + CONSECUTIVE_PAUSE_SECONDS
                    )
                    event(
                        s,
                        "CONSECUTIVE_LOSS_COOLDOWN",
                        losses=s["consecutive_losses"],
                        pause_seconds=CONSECUTIVE_PAUSE_SECONDS,
                    )
        else:
            s["consecutive_losses"] = 0

        s["last_close_ts"] = ts_now
        s["position"] = None
    else:
        remaining_fraction = 1.0 - fraction

        pos["quantity"] = old_quantity * remaining_fraction
        pos["entry_fee"] = (
            f(pos.get("entry_fee")) * remaining_fraction
        )
        pos["funding_pnl"] = (
            f(pos.get("funding_pnl")) * remaining_fraction
        )
        pos["margin_used"] = (
            f(pos.get("margin_used")) * remaining_fraction
        )
        pos["notional"] = (
            f(pos.get("notional")) * remaining_fraction
        )
        pos["partial_taken"] = True

    s["peak_equity"] = max(s["peak_equity"], s["equity"])
    return True


# ============================================================
# MEASUREMENT ADDITIONS (V20.15, 2026-11-20)
#
# Everything in this section is accounting only: the real-risk
# monitor + risk-cap shadow ledger, the Stage 0 window split and
# the A/B/C entry funnel. None of it changes a quantity, a price,
# a timing or a veto in the trading path. The risk caps are
# evaluated as counterfactuals on real entries (shadow); the main
# bot never skips or resizes an entry because of them.
# ============================================================

def _new_risk_shadow():
    return {
        "version": 1,
        "started_at": iso_now(),
        "caps_pct": [c for c in RISK_SHADOW_CAPS_PCT],
        "entries": [],
        "totals": {
            f"{c:g}": {
                "entries": 0, "over_entries": 0, "over_closed": 0,
                "over_net_pnl": 0.0, "over_r": 0.0,
                "taken_closed": 0, "taken_net_pnl": 0.0,
            } for c in RISK_SHADOW_CAPS_PCT
        },
        # "If every over-cap entry had been skipped" equity path.
        # Settlement-basis approximation: no mark-to-market while a
        # trade is open, and the knock-on effect a skip would have
        # had on later trade sizes is NOT reproduced.
        "variant_equity": {
            f"{c:g}": {"equity": None, "peak": None, "max_dd_pct": 0.0}
            for c in RISK_SHADOW_CAPS_PCT
        },
        "open_key": None,
        "last_error": None,
    }


def _risk_shadow_ensure(s):
    rs = s.get("risk_shadow")
    if not isinstance(rs, dict) or "totals" not in rs:
        rs = _new_risk_shadow()
        s["risk_shadow"] = rs
    return rs


def _risk_shadow_record_entry(s):
    """Attach a counterfactual row to the position just opened."""
    try:
        pos = s.get("position") or {}
        sz = pos.get("sizing") or {}
        if not sz:
            return
        rs = _risk_shadow_ensure(s)
        eff = f(sz.get("effective_risk_pct"))
        entry_equity = f(pos.get("entry_equity"))
        row = {
            "key": i(pos.get("opened_timestamp")),
            "entry_time": pos.get("entry_time"),
            "setup": pos.get("setup"),
            "side": pos.get("side"),
            "entry_equity": entry_equity,
            "effective_risk_pct": eff,
            "planned_risk_usd": f(sz.get("planned_risk_usd")),
            "clamp_action": sz.get("clamp_action"),
            "over": {},
            "closed": False,
            "net_pnl": None,
            "r_sum": None,
        }
        for cap in RISK_SHADOW_CAPS_PCT:
            ck = f"{cap:g}"
            over = eff > cap
            row["over"][ck] = over
            rs["totals"][ck]["entries"] += 1
            if over:
                rs["totals"][ck]["over_entries"] += 1
            ve = rs["variant_equity"][ck]
            if ve.get("equity") is None:
                ve["equity"] = entry_equity
                ve["peak"] = entry_equity
        rs["entries"].append(row)
        rs["entries"] = rs["entries"][-RISK_SHADOW_ENTRIES_LIMIT:]
        rs["open_key"] = row["key"]
    except Exception as exc:  # measurement must never break trading
        try:
            _risk_shadow_ensure(s)["last_error"] = (
                f"{type(exc).__name__}: {exc}"
            )
        except Exception:
            pass


def _risk_shadow_record_close(s, total_net, total_r):
    """Write the round-trip result back to the open shadow row."""
    try:
        rs = s.get("risk_shadow")
        if not isinstance(rs, dict) or "totals" not in rs:
            return
        key = rs.get("open_key")
        if key is None:
            return
        row = next(
            (r for r in rs.get("entries", []) if r.get("key") == key),
            None,
        )
        if row is not None:
            row["closed"] = True
            row["net_pnl"] = total_net
            row["r_sum"] = total_r
        for cap in RISK_SHADOW_CAPS_PCT:
            ck = f"{cap:g}"
            over = (row or {}).get("over", {}).get(ck)
            if over is None:
                continue
            tot = rs["totals"][ck]
            if over:
                tot["over_closed"] += 1
                tot["over_net_pnl"] += total_net
                tot["over_r"] += total_r
            else:
                tot["taken_closed"] += 1
                tot["taken_net_pnl"] += total_net
                ve = rs["variant_equity"][ck]
                if ve.get("equity") is not None:
                    ve["equity"] = f(ve["equity"]) + total_net
                    ve["peak"] = max(
                        f(ve.get("peak"), ve["equity"]), ve["equity"]
                    )
                    peak = max(f(ve.get("peak")), 0.01)
                    dd = max(
                        0.0, (peak - ve["equity"]) / peak * 100.0
                    )
                    ve["max_dd_pct"] = max(f(ve.get("max_dd_pct")), dd)
        rs["open_key"] = None
    except Exception:
        pass


def _risk_monitor_payload(s):
    rs = _risk_shadow_ensure(s)
    pos = s.get("position") or {}
    effs = []
    for t in s.get("trades") or []:
        sz = t.get("sizing")
        if isinstance(sz, dict) and sz.get("effective_risk_pct") is not None:
            effs.append(f(sz["effective_risk_pct"]))
    if isinstance(pos.get("sizing"), dict):
        effs.append(f(pos["sizing"].get("effective_risk_pct")))
    dist = {"count": 0, "max": None, "median": None}
    if effs:
        ordered = sorted(effs)
        dist = {
            "count": len(ordered),
            "max": ordered[-1],
            "median": ordered[len(ordered) // 2],
        }
    return {
        "note": (
            "リスク上限はShadow測定のみ（本隊の見送り・サイズ変更は"
            "行わない）。variant_equityは決済ベース近似で、見送りに"
            "よる後続トレードのサイズ変化は再現しない。"
        ),
        "caps_pct": rs.get("caps_pct"),
        "totals": rs.get("totals"),
        "variant_equity": rs.get("variant_equity"),
        "entries": (rs.get("entries") or [])[-20:],
        "effective_risk_distribution": dist,
        "current_position_sizing": pos.get("sizing"),
    }


# ------------------------------------------------------------
# Stage 0 windows. W1 is the live all-time window and is NEVER
# reset or hidden: the all-time max_drawdown_pct keeps updating
# exactly as before. W2 exists only as a separated evaluation
# window and starts solely via STAGE0_W2_STARTED_AT (owner
# approval); until then it stays "not_started".
# ------------------------------------------------------------

def _stage0_start_date(s):
    dates = []
    hist = s.get("equity_history") or []
    if hist and hist[0].get("timestamp"):
        dates.append(str(hist[0]["timestamp"])[:10])
    trades = s.get("trades") or []
    if trades and trades[0].get("entry_time"):
        dates.append(str(trades[0]["entry_time"])[:10])
    return min(dates) if dates else utc_date()


def _stage0_period_ok(started_iso):
    """True once 3 calendar months have passed since `started_iso`."""
    try:
        y, m, d = (int(x) for x in str(started_iso)[:10].split("-"))
    except Exception:
        return False
    m += 3
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    ty, tm, td = (int(x) for x in utc_date().split("-"))
    return (ty, tm, td) >= (y, m, d)


def _stage0_w1_snapshot(s):
    trades = s.get("trades") or []
    pnls = [f(t.get("net_pnl", t.get("pnl"))) for t in trades]
    gross_win = sum(x for x in pnls if x > 0)
    gross_loss = abs(sum(x for x in pnls if x < 0))
    pf = (
        gross_win / gross_loss if gross_loss > 0
        else (999.0 if gross_win > 0 else 0.0)
    )
    # Round trips: group the close records by their entry
    # (setup, entry_time, side), the same grouping the analysis
    # uses (82 records -> 61 round trips). stats_by_setup only
    # covers trades recorded under the current stats system.
    round_trips = len({
        (t.get("setup"), t.get("entry_time"), t.get("side"))
        for t in trades
    })
    started = _stage0_start_date(s)
    expectancy = (sum(pnls) / len(pnls)) if pnls else 0.0
    max_dd = f(s.get("max_drawdown_pct"))
    return {
        "id": "W1",
        "label": "現行ウィンドウ（V20系・全期間）",
        "started_at": started,
        "ended_at": None,
        "status": "active",
        "basis": "all-time counters (records = official count, "
                 "round trips shown alongside)",
        "start_equity": f(s.get("initial_equity"), INITIAL_EQUITY),
        "end_equity": f(s.get("equity")),
        "peak_equity": f(s.get("peak_equity")),
        "max_dd_pct": max_dd,
        "closed_records": len(trades),
        "round_trips": round_trips,
        "pf": pf,
        "expectancy_per_record": expectancy,
        "verdict": {
            "trades": len(trades) >= 100,
            "period": _stage0_period_ok(started),
            "expectancy": expectancy > 0,
            "pf": pf >= 1.2,
            "dd": max_dd <= 15.0,
        },
        "verdict_note": (
            "DD 42.1% のため本ウィンドウでの合格は不可能（確定）"
            if max_dd > 15.0 else ""
        ),
    }


def _stage0_w2_blank():
    return {
        "id": "W2",
        "label": "新測定ウィンドウ",
        "started_at": None,
        "ended_at": None,
        "status": "not_started",
        "basis": "window counters from activation",
        "start_equity": None,
        "end_equity": None,
        "peak_equity": None,
        "max_dd_pct": 0.0,
        "closed_records": 0,
        "round_trips": 0,
        "gross_win": 0.0,
        "gross_loss": 0.0,
        "net_pnl": 0.0,
        "pf": None,
        "expectancy_per_record": None,
        "trades_len_at_start": None,
        "verdict": None,
        "verdict_note": "未開始（開始は本隊変更の採用時に別途承認）",
    }


def _stage0_ensure(s, marked_equity=None):
    st = s.get("stage0")
    if not isinstance(st, dict) or len(st.get("windows") or []) != 2:
        st = {
            "version": 1,
            "current_window_id": "W1",
            "windows": [_stage0_w1_snapshot(s), _stage0_w2_blank()],
        }
        s["stage0"] = st
    w2 = st["windows"][1]
    if STAGE0_W2_STARTED_AT and w2.get("status") == "not_started":
        # Activation (owner-approved code change only): freeze W1
        # at the activation-time counters and open W2.
        snap = _stage0_w1_snapshot(s)
        snap["status"] = "closed"
        snap["ended_at"] = STAGE0_W2_STARTED_AT
        st["windows"][0] = snap
        eq = f(s.get("equity"))
        w2.update({
            "started_at": STAGE0_W2_STARTED_AT,
            "status": "active",
            "start_equity": eq,
            "end_equity": eq,
            "peak_equity": eq,
            "trades_len_at_start": len(s.get("trades") or []),
            "verdict_note": "",
        })
        st["current_window_id"] = "W2"
    if w2.get("status") != "active":
        snap = _stage0_w1_snapshot(s)
        snap["status"] = "active"
        snap["ended_at"] = None
        st["windows"][0] = snap
    else:
        if marked_equity is not None:
            w2["peak_equity"] = max(
                f(w2.get("peak_equity"), f(w2.get("start_equity"))),
                marked_equity,
            )
            peak = max(f(w2.get("peak_equity")), 0.01)
            dd = max(0.0, (peak - marked_equity) / peak * 100.0)
            w2["max_dd_pct"] = max(f(w2.get("max_dd_pct")), dd)
            w2["end_equity"] = marked_equity
        recs = len(s.get("trades") or []) - i(
            w2.get("trades_len_at_start")
        )
        w2["closed_records"] = recs
        gw, gl = f(w2.get("gross_win")), f(w2.get("gross_loss"))
        w2["pf"] = (
            gw / gl if gl > 0 else (999.0 if gw > 0 else 0.0)
        )
        w2["expectancy_per_record"] = (
            f(w2.get("net_pnl")) / recs if recs else None
        )
        w2["verdict"] = {
            "trades": recs >= 100,
            "period": _stage0_period_ok(w2.get("started_at")),
            "expectancy": f(w2.get("net_pnl")) > 0 and recs > 0,
            "pf": (w2["pf"] or 0.0) >= 1.2,
            "dd": f(w2.get("max_dd_pct")) <= 15.0,
        }
    return st


def _stage0_record_close(s, total_net):
    try:
        st = _stage0_ensure(s)
        w2 = st["windows"][1]
        if w2.get("status") != "active":
            return
        w2["round_trips"] = i(w2.get("round_trips")) + 1
        w2["net_pnl"] = f(w2.get("net_pnl")) + total_net
        if total_net > 0:
            w2["gross_win"] = f(w2.get("gross_win")) + total_net
        elif total_net < 0:
            w2["gross_loss"] = f(w2.get("gross_loss")) + abs(total_net)
    except Exception:
        pass


# ------------------------------------------------------------
# Entry funnel (A/B/C zero-trade diagnosis). Two stages per
# cycle: candidate formation vs gate rejection, then selection
# vs the reason a formed candidate was not taken.
# ------------------------------------------------------------

def _empty_funnel_bucket():
    return {
        "candidates": 0,
        "gate_rejected": {"score": 0, "cost": 0, "other": 0},
        "selected": 0,
        "blocked": {
            "event": 0, "dd": 0, "priority": 0, "position_open": 0,
            "open_failed": 0, "risk_lock": 0,
        },
        "opened": 0,
    }


def _empty_funnel_context():
    return {
        "flat": 0, "position_open": 0, "event_blocked": 0,
        "dd_band_10": 0, "dd_band_20": 0, "dd_band_30": 0,
    }


def _funnel_ensure(s):
    fn = s.get("entry_funnel")
    if not isinstance(fn, dict) or "by_setup" not in fn:
        fn = {
            "version": 1,
            "started_at": iso_now(),
            "cycles_evaluated": 0,
            "context_cycles": _empty_funnel_context(),
            "by_setup": {
                k: _empty_funnel_bucket()
                for k in ("H", "A", "B", "C", "F", "E", "D")
            },
            "top_reasons": {},
            "daily": {},
        }
        s["entry_funnel"] = fn
    for k in ("H", "A", "B", "C", "F", "E", "D"):
        fn["by_setup"].setdefault(k, _empty_funnel_bucket())
    return fn


def _funnel_classify(reason):
    r = reason or ""
    if "スコア不足" in r:
        return "score"
    if "コストフィルター" in r:
        return "cost"
    return "other"


def _funnel_top(top, key):
    if top is None:
        return
    if key in top:
        top[key] += 1
    elif len(top) < ENTRY_FUNNEL_TOP_REASONS_LIMIT:
        top[key] = 1


def _funnel_apply(t, top, notes, candidates, best, finfo, dd_pct,
                  ev_blocked, has_position, cons_side, fresh_copy):
    cc = t["context_cycles"]
    bs = t["by_setup"]
    cc["position_open" if has_position else "flat"] += 1
    if ev_blocked:
        cc["event_blocked"] += 1
    if dd_pct >= 30.0:
        cc["dd_band_30"] += 1
    elif dd_pct >= 20.0:
        cc["dd_band_20"] += 1
    elif dd_pct >= 10.0:
        cc["dd_band_10"] += 1

    # Stage 1 (house): gate rejections from evaluate_entry notes.
    for note in notes:
        head, _, reason = note.partition(": ")
        setup = head.split("/")[0].strip()
        if setup not in ("H", "A", "B", "C", "F"):
            continue
        bs.setdefault(setup, _empty_funnel_bucket())
        bs[setup]["gate_rejected"][_funnel_classify(reason)] += 1
        _funnel_top(top, f"{head}|{reason}")

    # Stage 1 + 2 (house): formed candidates and their fate.
    house_marker = finfo.get("house")
    for cand in candidates:
        bs.setdefault(cand["setup"], _empty_funnel_bucket())
        bs[cand["setup"]]["candidates"] += 1
    for cand in candidates:
        b = bs[cand["setup"]]
        if best is not None and cand is best:
            if house_marker == "opened":
                b["selected"] += 1
                b["opened"] += 1
            elif house_marker == "open_failed":
                b["selected"] += 1
                b["blocked"]["open_failed"] += 1
            elif house_marker == "event":
                b["selected"] += 1
                b["blocked"]["event"] += 1
            elif house_marker == "dd":
                b["selected"] += 1
                b["blocked"]["dd"] += 1
            elif house_marker == "risk_lock":
                b["blocked"]["risk_lock"] += 1
            elif house_marker == "position_open":
                b["blocked"]["position_open"] += 1
            else:
                b["blocked"]["priority"] += 1
        else:
            if house_marker == "position_open":
                b["blocked"]["position_open"] += 1
            elif house_marker == "risk_lock":
                b["blocked"]["risk_lock"] += 1
            else:
                b["blocked"]["priority"] += 1

    # Stage 1 + 2 (E / D): the signal itself is the candidate.
    for setup, present, marker, gate_reason in (
        ("E", bool(cons_side), finfo.get("E"), finfo.get("E_reason")),
        ("D", bool(fresh_copy), finfo.get("D"), finfo.get("D_reason")),
    ):
        b = bs[setup]
        if present:
            b["candidates"] += 1
        if marker == "gate":
            b["gate_rejected"][_funnel_classify(gate_reason)] += 1
            if gate_reason:
                _funnel_top(top, f"{setup}|{gate_reason}")
        elif marker == "opened":
            b["selected"] += 1
            b["opened"] += 1
        elif marker == "open_failed":
            b["selected"] += 1
            b["blocked"]["open_failed"] += 1
        elif marker in ("event", "dd", "priority", "position_open",
                        "risk_lock"):
            b["blocked"][marker] += 1


def _entry_funnel_update(s, notes, candidates, best, finfo, dd_pct,
                         ev_blocked, has_position, cons_side,
                         fresh_copy):
    try:
        fn = _funnel_ensure(s)
        fn["cycles_evaluated"] += 1
        _funnel_apply(
            fn, fn["top_reasons"], notes, candidates, best, finfo,
            dd_pct, ev_blocked, has_position, cons_side, fresh_copy,
        )
        day = utc_date()
        daily = fn["daily"].setdefault(day, {
            "context_cycles": _empty_funnel_context(),
            "by_setup": {
                k: _empty_funnel_bucket()
                for k in ("H", "A", "B", "C", "F", "E", "D")
            },
        })
        daily["by_setup"].setdefault("H", _empty_funnel_bucket())
        _funnel_apply(
            daily, None, notes, candidates, best, finfo,
            dd_pct, ev_blocked, has_position, cons_side, fresh_copy,
        )
        days = sorted(fn["daily"].keys())
        for old in days[:-ENTRY_FUNNEL_DAILY_DAYS]:
            del fn["daily"][old]
    except Exception:
        pass


def _entry_funnel_payload(s):
    fn = s.get("entry_funnel") or {}
    top = sorted(
        (fn.get("top_reasons") or {}).items(),
        key=lambda kv: -kv[1],
    )[:20]
    return {
        "started_at": fn.get("started_at"),
        "cycles_evaluated": fn.get("cycles_evaluated", 0),
        "context_cycles": fn.get("context_cycles"),
        "by_setup": fn.get("by_setup"),
        "top_reasons": dict(top),
    }


def open_position(s, candidate, candle_ts, risk_multiplier=1.0,
                  now_s=None):
    ts_now = int(now_s) if now_s is not None else now_ts()
    side = candidate["side"]
    entry = candidate["entry_price"]
    stop = candidate["stop_price"]

    cur_dd_pct = current_drawdown_pct(s, s["equity"])
    if (
        candidate.get("setup") == "H"
        and APEX_VOL_TARGET_RISK_PCT > 0
        and cur_dd_pct < APEX_VOL_TARGET_DD_THRESHOLD
    ):
        target_risk_frac = APEX_VOL_TARGET_RISK_PCT
    else:
        target_risk_frac = RISK_PER_TRADE * risk_multiplier

    sizing = size_position(
        s["equity"], entry, stop, target_risk_frac
    )
    if not sizing:
        return False, "数量計算失敗（資金・損切り幅が不正など）"

    quantity = sizing["quantity"]
    notional = sizing["notional"]
    fee = notional * FEE_RATE

    if fee >= s["equity"]:
        return False, "手数料が資金を超過"
    if notional < 10.0:
        return False, "想定元本が最小注文未満"

    entry_equity = s["equity"]
    s["equity"] -= fee

    distance = candidate["risk_distance"]
    risk_usd = quantity * (distance + entry * ROUND_TRIP_COST_RATE)

    s["position"] = {
        "side": side,
        "entry_price": entry,
        "quantity": quantity,
        "leverage": LEVERAGE,
        "margin_used": sizing["margin_used"],
        "notional": notional,
        "planned_risk": risk_usd,
        "effective_risk_pct": risk_usd / entry_equity * 100,
        "stop_price": stop,
        "initial_stop_price": stop,
        "risk_distance": distance,
        "entry_fee": fee,
        "funding_pnl": 0.0,
        "entry_time": iso_of(ts_now),
        "opened_timestamp": ts_now,
        "last_funding_ts": ts_now,
        "last_checked_candle_ts": candle_ts,
        "entry_signal_score": candidate["score"],
        "score": candidate["score"],
        "score_breakdown": candidate["score_breakdown"],
        "setup": candidate["setup"],
        "regime": candidate["regime"],
        "origin_build": BUILD,
        "targets": candidate["targets"],
        "zone_room_r": candidate.get("zone_room_r"),
        "entry_rsi": candidate.get("entry_rsi"),
        "atr_percentile": candidate.get("atr_percentile"),
        "source_trader": candidate.get("source_trader"),
        "source_trader_label": candidate.get("source_trader_label"),
        "source_entry_price": candidate.get("source_entry_price"),
        "copy_source_event_ts": candidate.get("copy_source_event_ts"),
        "copy_detection_lag_seconds": candidate.get(
            "copy_detection_lag_seconds"
        ),
        "consensus_ratio": candidate.get("consensus_ratio"),
        "consensus_long_count": candidate.get("consensus_long_count"),
        "consensus_short_count": candidate.get(
            "consensus_short_count"
        ),
        "consensus_flat_count": candidate.get("consensus_flat_count"),
        "consensus_members": candidate.get("consensus_members"),
        "qty_initial": quantity,
        "risk_usd_initial": risk_usd,
        "entry_equity": entry_equity,
        "risk_multiplier": risk_multiplier,
        "tp1_taken": False,
        "tp2_taken": False,
        "hold_extensions": 0,
        "trend_flip_exit": False,
        "runner_floor_active": False,
        "partial_taken": False,
        "be_moved": False,
        "trail_active": False,
        "best_price": candidate["reference_price"],
        "worst_price": candidate["reference_price"],
        "mfe_r": 0.0,
        "mae_r": 0.0,
        "acc_net_pnl": 0.0,
        "acc_fees": fee,
        "acc_funding": 0.0,
        "acc_r": 0.0,
        "saw_stop_loss": False,
        "breakout_level": candidate.get("breakout_level"),
        "last_managed_4h_ts": i(candidate.get("apex_4h_ts")),
        "bars_4h": 0,
        "close_mfe_r": 0.0,
        "apex_er10": candidate.get("apex_er10"),
        "apex_atr_4h": candidate.get("apex_atr_4h"),
        "cross_asset_dirs": candidate.get("cross_asset_dirs"),
    }

    s["position"].update(entry_event_fields(s, ts_now))

    # V20.15: sizing provenance block (measurement only; the
    # quantity / prices above are unchanged). planned_risk_usd is
    # the same value as the position's planned_risk, decomposed
    # into pure price risk and round-trip cost.
    s["position"]["sizing"] = {
        "entry_price": entry,
        "stop_price": stop,
        "quantity": quantity,
        "risk_distance": distance,
        "stop_loss_usd": quantity * distance,
        "cost_usd": quantity * entry * ROUND_TRIP_COST_RATE,
        "planned_risk_usd": risk_usd,
        "effective_risk_pct": (
            risk_usd / entry_equity * 100 if entry_equity > 0 else 0.0
        ),
        "r_unit_usd": risk_usd,
        "margin_usd": sizing["margin_used"],
        "margin_pct": (
            sizing["margin_used"] / entry_equity * 100
            if entry_equity > 0 else 0.0
        ),
        "risk_budget_usd": sizing.get("risk_budget_usd"),
        "nominal_risk_pct": RISK_PER_TRADE * risk_multiplier * 100,
        "risk_multiplier": risk_multiplier,
        "risk_quantity_pre_clamp": sizing.get(
            "risk_quantity_pre_clamp"
        ),
        "clamp_action": sizing.get("clamp_action"),
        "sl_distance_pct": sizing.get("sl_distance_pct"),
        "est_cost_r": sizing.get("est_cost_r"),
        "margin_required_usd": sizing.get("margin_required_usd"),
        "liquidation_distance_pct": sizing.get(
            "liquidation_distance_pct"
        ),
        "dd_pct_at_entry": current_drawdown_pct(s, entry_equity),
    }
    _risk_shadow_record_entry(s)

    if candidate.get("source_trader"):
        event(
            s,
            "COPY_ENTRY",
            trader=candidate["source_trader"],
            label=candidate.get("source_trader_label"),
            side=side,
            source_entry_price=candidate.get("source_entry_price"),
            entry_price=entry,
            source_event_ts=candidate.get("copy_source_event_ts"),
            detection_lag_seconds=candidate.get(
                "copy_detection_lag_seconds"
            ),
        )

    if candidate.get("consensus_members") is not None:
        event(
            s,
            "CONSENSUS_ENTRY",
            side=side,
            entry_price=entry,
            consensus_ratio=candidate.get("consensus_ratio"),
            long_count=candidate.get("consensus_long_count"),
            short_count=candidate.get("consensus_short_count"),
            flat_count=candidate.get("consensus_flat_count"),
            members=candidate.get("consensus_members"),
        )

    s["last_entry_candle"] = candle_ts
    if candidate.get("setup") == "H" and candidate.get("apex_4h_ts"):
        s["last_apex_4h_candle"] = i(candidate.get("apex_4h_ts"))
    # The post-cooldown half-risk flag is consumed by this entry.
    s["next_risk_multiplier"] = 1.0

    event(
        s,
        "POSITION_OPENED",
        side=side,
        setup=candidate["setup"],
        regime=candidate["regime"],
        score=candidate["score"],
        entry_price=entry,
        stop_price=stop,
        quantity=quantity,
        leverage=LEVERAGE,
        effective_risk_pct=s["position"]["effective_risk_pct"],
        clamp_action=s["position"]["sizing"]["clamp_action"],
        margin_pct=round(s["position"]["sizing"]["margin_pct"], 2),
    )

    return True, side + " opened (" + candidate["setup"] + ")"


# ============================================================
# RISK STATE
# ============================================================

def current_drawdown_pct(s, marked_equity):
    peak = max(f(s.get("peak_equity")), marked_equity, 0.01)
    return max(0.0, (peak - marked_equity) / peak * 100.0)


def refresh_risk_state(s, marked_equity, now_s=None):
    """Daily reset, daily loss lock, DD pause. Returns current DD pct."""
    ts_now = int(now_s) if now_s is not None else now_ts()

    if s.get("daily_date") != date_of(ts_now):
        s["daily_date"] = date_of(ts_now)
        s["daily_start_equity"] = marked_equity
        s["daily_loss_lock"] = False
        s["daily_stop_count"] = 0
        s["daily_loss_alerted"] = False
        s["daily_stop_alerted"] = False
        event(s, "DAILY_RESET")

    if PAPER_NEVER_STOP:
        # V20.8: clear any lock inherited from a pre-V20.8 state
        # file; in paper mode the engine never halts entries.
        s["daily_loss_lock"] = False
        s["drawdown_pause_until"] = 0
        s["consecutive_lock_until"] = 0

    daily_start = max(f(s.get("daily_start_equity")), 0.01)
    daily_loss_pct = max(
        0.0, (daily_start - marked_equity) / daily_start * 100.0
    )

    if daily_loss_pct >= DAILY_LOSS_LIMIT * 100:
        if PAPER_NEVER_STOP:
            if not s.get("daily_loss_alerted"):
                event(s, "DAILY_LOSS_LIMIT_CROSSED",
                      daily_loss_pct=daily_loss_pct)
            s["daily_loss_alerted"] = True
        else:
            if not s["daily_loss_lock"]:
                event(s, "DAILY_LOSS_LOCK", daily_loss_pct=daily_loss_pct)
            s["daily_loss_lock"] = True

    if i(s.get("daily_stop_count")) >= DAILY_STOP_LIMIT:
        if PAPER_NEVER_STOP:
            if not s.get("daily_stop_alerted"):
                event(s, "DAILY_STOP_LIMIT_CROSSED",
                      stops=s["daily_stop_count"])
            s["daily_stop_alerted"] = True
        else:
            if not s["daily_loss_lock"]:
                event(s, "DAILY_STOP_LOCK", stops=s["daily_stop_count"])
            s["daily_loss_lock"] = True

    s["peak_equity"] = max(f(s.get("peak_equity")), marked_equity)
    dd = current_drawdown_pct(s, marked_equity)
    s["max_drawdown_pct"] = max(f(s.get("max_drawdown_pct")), dd)

    if dd >= DD_HARD_PAUSE:
        if PAPER_NEVER_STOP:
            if not s.get("dd_limit_alerted"):
                event(s, "DRAWDOWN_LIMIT_CROSSED", drawdown_pct=dd)
            s["dd_limit_alerted"] = True
        elif s["drawdown_pause_until"] < ts_now:
            s["drawdown_pause_until"] = ts_now + DRAWDOWN_PAUSE_SECONDS
            event(s, "DRAWDOWN_PAUSE_STARTED", drawdown_pct=dd)
    elif dd < DD_HARD_PAUSE - 2.0:
        s["dd_limit_alerted"] = False

    if (
        s["drawdown_pause_until"]
        and s["drawdown_pause_until"] <= ts_now
    ):
        s["drawdown_pause_until"] = 0
        event(s, "DRAWDOWN_PAUSE_ENDED")

    return dd


def risk_controls(s, dd_pct):
    """Return (risk_multiplier, allowed_setups) for the next entry."""
    mult = 1.0
    allowed = APEX_LIVE_SETUPS if APEX_ENABLED else ("A", "B", "C", "F")
    if dd_pct >= DD_THROTTLE_2:
        mult = 0.25
        if not PAPER_NEVER_STOP and not APEX_ENABLED:
            allowed = ("A",)
    elif dd_pct >= DD_THROTTLE_1:
        mult = 0.5
    mult *= clamp(f(s.get("next_risk_multiplier"), 1.0), 0.1, 1.0)
    return mult, allowed


# ============================================================
# POSITION MANAGEMENT (V20 exit framework + V21.0 APEX engine)
# ============================================================

def _stop_reason(pos):
    if pos.get("trail_active"):
        return "TRAIL_STOP"
    if pos.get("be_moved"):
        return "BREAKEVEN_STOP"
    return "STOP_LOSS"


def _manage_position_apex(s, candles, price, ctx, ts_now):
    """V21.0 APEX exit engine for Setup H positions.

    Walks every new 15m closed bar in chronological order for exact
    hard-stop fills, and processes each newly closed 4h bar in order for:
      - Early breakout-failure exit (4h close back inside breakout level
        within APEX_EARLY_INVAL_4H_BARS while MFE < 1.0R)
      - Breakeven + RT-cost stop lock at MFE >= 1.3R
      - Dual monotonic trailing stop (tighter of 4h 20-bar Donchian and
        best_price -/+ 3.2 x ATR_4h Chandelier) once MFE >= 0.5R
      - 20-day (120 x 4h bars) max hold.
    """
    pos = s.get("position")
    if not pos:
        return

    side = pos["side"]
    entry = f(pos.get("entry_price"))
    distance = max(f(pos.get("risk_distance")), 0.01)
    targets = pos.get("targets") or {}
    be_price = f(targets.get("be_price")) or (
        entry + (1.0 if side == "LONG" else -1.0)
        * entry * ROUND_TRIP_COST_RATE
    )

    c4 = (ctx or {}).get("candles_4h") or []
    atr4_list = atr_series(c4, 14) if len(c4) >= 15 else []

    cursor = i(pos.get("last_checked_candle_ts"))

    for candle in candles:
        if candle["t"] <= cursor:
            continue

        high = candle["h"]
        low = candle["l"]
        close = candle["c"]
        candle_ts_s = candle["t"] // 1000
        candle_end_ms = i(candle.get("T")) or (candle["t"] + 15 * 60_000 - 1)

        if side == "LONG":
            favorable = high - entry
            adverse = entry - low
            pos["best_price"] = max(f(pos.get("best_price"), entry), high)
            pos["worst_price"] = min(f(pos.get("worst_price"), entry), low)
        else:
            favorable = entry - low
            adverse = high - entry
            pos["best_price"] = min(f(pos.get("best_price"), entry), low)
            pos["worst_price"] = max(f(pos.get("worst_price"), entry), high)
        pos["mfe_r"] = max(f(pos.get("mfe_r")), favorable / distance)
        pos["mae_r"] = max(f(pos.get("mae_r")), adverse / distance)

        # 1. Hard stop check first (conservative gap-through fill).
        stop = f(pos.get("stop_price"))
        stop_hit = (low <= stop) if side == "LONG" else (high >= stop)
        if stop_hit:
            fill_ref = min(stop, close) if side == "LONG" else max(stop, close)
            reason = _stop_reason(pos)
            if reason == "STOP_LOSS":
                pos["saw_stop_loss"] = True
            close_position(
                s, fill_ref, reason,
                extra_slippage=STOP_EXTRA_SLIPPAGE,
                now_s=candle_ts_s,
            )
            return

        # 2. Process any 4h bars that closed at or before this 15m bar.
        last_4h = i(pos.get("last_managed_4h_ts"))
        for j4, bar4 in enumerate(c4):
            bar4_t = bar4["t"]
            bar4_end = i(bar4.get("T")) or (bar4_t + 240 * 60_000 - 1)
            if bar4_t <= last_4h or bar4_end > candle_end_ms:
                continue

            pos["bars_4h"] = i(pos.get("bars_4h")) + 1
            pos["last_managed_4h_ts"] = bar4_t
            last_4h = bar4_t
            c4_fav = (
                (bar4["c"] - entry) if side == "LONG" else (entry - bar4["c"])
            )
            pos["close_mfe_r"] = max(
                f(pos.get("close_mfe_r")), c4_fav / distance
            )

            # Early breakout failure invalidation.
            brk_level = pos.get("breakout_level")
            if (
                brk_level is not None
                and pos["bars_4h"] <= APEX_EARLY_INVAL_4H_BARS
                and f(pos.get("mfe_r")) < APEX_EARLY_INVAL_MAX_MFE_R
            ):
                c4_c = bar4["c"]
                failed = (
                    (side == "LONG" and c4_c < f(brk_level))
                    or (side == "SHORT" and c4_c > f(brk_level))
                )
                if failed:
                    event(
                        s, "EARLY_BREAKOUT_FAIL",
                        side=side,
                        bars_4h=pos["bars_4h"],
                        close_4h=c4_c,
                        breakout_level=f(brk_level),
                        mfe_r=round(f(pos.get("mfe_r")), 3),
                    )
                    close_position(
                        s, close, "EARLY_BREAKOUT_FAIL", now_s=candle_ts_s,
                    )
                    return

            # Max hold cap (20 days = 120 x 4h bars).
            if pos["bars_4h"] >= APEX_MAX_HOLD_4H_BARS:
                close_position(s, close, "MAX_HOLD_TIME", now_s=candle_ts_s)
                return

            # Breakeven (1.8R), 4h-close profit floor (3.0R->1.0R), & Dual Trail.
            new_stop = f(pos.get("stop_price"))
            if f(pos.get("mfe_r")) >= APEX_BE_AT_R:
                if (side == "LONG" and be_price > new_stop) or (
                    side == "SHORT" and be_price < new_stop
                ):
                    new_stop = be_price
                    pos["be_moved"] = True

            if (
                APEX_CLOSE_FLOOR_ARM_R > 0
                and f(pos.get("close_mfe_r")) >= APEX_CLOSE_FLOOR_ARM_R
            ):
                fl_stop = (
                    entry + distance * APEX_CLOSE_FLOOR_LOCK_R
                    if side == "LONG"
                    else entry - distance * APEX_CLOSE_FLOOR_LOCK_R
                )
                if (side == "LONG" and fl_stop > new_stop) or (
                    side == "SHORT" and fl_stop < new_stop
                ):
                    new_stop = fl_stop
                    pos["runner_floor_active"] = True
                    pos["trail_active"] = True

            if f(pos.get("mfe_r")) >= APEX_TRAIL_ARM_R:
                start_d = max(0, j4 - APEX_EXIT_DONCHIAN + 1)
                if side == "LONG":
                    d_stop = min(c4[k]["l"] for k in range(start_d, j4 + 1))
                else:
                    d_stop = max(c4[k]["h"] for k in range(start_d, j4 + 1))

                atr4_idx = j4 - (len(c4) - len(atr4_list))
                if 0 <= atr4_idx < len(atr4_list) and atr4_list[atr4_idx] > 0:
                    av4 = atr4_list[atr4_idx]
                else:
                    av4 = max(f(pos.get("apex_atr_4h")), close * 0.01)

                if side == "LONG":
                    c_stop = f(pos.get("best_price")) - APEX_EXIT_CHANDELIER_ATR * av4
                    cand_stop = max(d_stop, c_stop)
                    if cand_stop > new_stop:
                        new_stop = cand_stop
                        pos["trail_active"] = True
                else:
                    c_stop = f(pos.get("best_price")) + APEX_EXIT_CHANDELIER_ATR * av4
                    cand_stop = min(d_stop, c_stop)
                    if cand_stop < new_stop:
                        new_stop = cand_stop
                        pos["trail_active"] = True

            if new_stop != f(pos.get("stop_price")):
                pos["stop_price"] = new_stop

        pos["last_checked_candle_ts"] = candle["t"]
        cursor = candle["t"]


def manage_position(s, candles, price, ctx, funding, now_s=None):
    pos = s.get("position")
    if not pos:
        return

    ts_now = int(now_s) if now_s is not None else now_ts()

    apply_funding(s, funding, ts_now)

    pos = s.get("position")
    if not pos:
        return

    if pos.get("setup") == "H":
        _manage_position_apex(s, candles, price, ctx, ts_now)
        return

    side = pos["side"]
    entry = f(pos.get("entry_price"))
    distance = max(f(pos.get("risk_distance")), 0.01)
    targets = pos.get("targets") or {}
    tp1 = f(targets.get("tp1_price"))
    tp2 = f(targets.get("tp2_price"))
    be_price = f(targets.get("be_price")) or (
        entry + (1.0 if side == "LONG" else -1.0)
        * entry * ROUND_TRIP_COST_RATE
    )
    av = max(f(ctx.get("atr")) if ctx else 0.0, 0.01)

    cursor = i(pos.get("last_checked_candle_ts"))

    for candle in candles:
        if candle["t"] <= cursor:
            continue

        high = candle["h"]
        low = candle["l"]
        close = candle["c"]
        candle_ts_s = candle["t"] // 1000

        # --- MFE / MAE tracking (in R) ---
        if side == "LONG":
            favorable = high - entry
            adverse = entry - low
            pos["best_price"] = max(f(pos.get("best_price"), entry), high)
            pos["worst_price"] = min(f(pos.get("worst_price"), entry), low)
        else:
            favorable = entry - low
            adverse = high - entry
            pos["best_price"] = min(f(pos.get("best_price"), entry), low)
            pos["worst_price"] = max(f(pos.get("worst_price"), entry), high)
        pos["mfe_r"] = max(f(pos.get("mfe_r")), favorable / distance)
        pos["mae_r"] = max(f(pos.get("mae_r")), adverse / distance)

        # --- Stop check first (conservative). Stop always re-read from
        # the position so trail/BE updates from earlier candles in this
        # same catch-up pass apply to later candles (V19 stale-stop bug).
        stop = f(pos.get("stop_price"))
        stop_hit = (low <= stop) if side == "LONG" else (high >= stop)
        if stop_hit:
            # Realistic fill: worse of the stop and the candle close
            # (gap-through), then extra adverse slippage in close_position.
            if side == "LONG":
                fill_ref = min(stop, close)
            else:
                fill_ref = max(stop, close)
            reason = _stop_reason(pos)
            if reason == "STOP_LOSS":
                pos["saw_stop_loss"] = True
            close_position(
                s, fill_ref, reason,
                extra_slippage=STOP_EXTRA_SLIPPAGE,
                now_s=candle_ts_s,
            )
            return

        # --- Breakeven at +1R: REMOVED in V20.7 ---
        # The stop stays at the structural level until the post-TP1
        # Chandelier trail or the +2R profit floor lifts it. The old
        # +1R breakeven move glued the stop to entry and killed
        # runners on ordinary pullbacks (see V20.7 note above).

        # --- Partial take-profit 1: +1.5R, 20% of initial quantity ---
        if not pos.get("tp1_taken") and tp1 > 0:
            hit = high >= tp1 if side == "LONG" else low <= tp1
            if hit:
                qty_now = f(pos.get("quantity"))
                qty_initial = max(f(pos.get("qty_initial"), qty_now), 1e-12)
                frac = clamp(
                    TP1_FRACTION * qty_initial / max(qty_now, 1e-12),
                    0.0, 1.0,
                )
                if frac > 0 and close_position(
                    s, tp1, "PARTIAL_TAKE_PROFIT_1", frac,
                    now_s=candle_ts_s,
                ):
                    pos = s.get("position")
                    if not pos:
                        return
                    pos["tp1_taken"] = True
                    pos["partial_taken"] = True

        # --- Partial take-profit 2: +3R, 20% of initial quantity ---
        pos = s.get("position")
        if not pos:
            return
        if pos.get("tp1_taken") and not pos.get("tp2_taken") and tp2 > 0:
            hit = high >= tp2 if side == "LONG" else low <= tp2
            if hit:
                qty_now = f(pos.get("quantity"))
                qty_initial = max(f(pos.get("qty_initial"), qty_now), 1e-12)
                frac = clamp(
                    TP2_FRACTION * qty_initial / max(qty_now, 1e-12),
                    0.0, 1.0,
                )
                if frac > 0 and close_position(
                    s, tp2, "PARTIAL_TAKE_PROFIT_2", frac,
                    now_s=candle_ts_s,
                ):
                    pos = s.get("position")
                    if not pos:
                        return
                    pos["tp2_taken"] = True

        # --- Chandelier trail on the runner (after TP1) ---
        pos = s.get("position")
        if not pos:
            return
        if pos.get("tp1_taken"):
            if side == "LONG":
                candidate_stop = f(pos.get("best_price")) - CHANDELIER_ATR * av
                new_stop = max(f(pos.get("stop_price")), candidate_stop)
                # Profit floor: once the trade has shown +2R, the stop
                # may not fall below entry + 1R (never return it all).
                if f(pos.get("mfe_r")) >= RUNNER_FLOOR_ARM_R:
                    floor_stop = entry + distance * RUNNER_FLOOR_R
                    if floor_stop > new_stop:
                        new_stop = floor_stop
                        pos["runner_floor_active"] = True
            else:
                candidate_stop = f(pos.get("best_price")) + CHANDELIER_ATR * av
                new_stop = min(f(pos.get("stop_price")), candidate_stop)
                if f(pos.get("mfe_r")) >= RUNNER_FLOOR_ARM_R:
                    floor_stop = entry - distance * RUNNER_FLOOR_R
                    if floor_stop < new_stop:
                        new_stop = floor_stop
                        pos["runner_floor_active"] = True
            # V20.7 runner room: until the profit floor arms
            # (MFE >= RUNNER_FLOOR_ARM_R), the trail may not pull the
            # stop tighter than entry -/+ RUNNER_ROOM_R. At TP1 depth
            # (1.5R ~= 3.5 x ATR) the raw Chandelier candidate sits
            # ~at entry, so without this room a full retracement
            # kills the runner right after the first partial -- the
            # exact failure of the 2026-11-02 Setup E short. The cap
            # never loosens a stop that is already tighter (legacy
            # positions keep the stop they have).
            if f(pos.get("mfe_r")) < RUNNER_FLOOR_ARM_R:
                if side == "LONG":
                    room_stop = entry - distance * RUNNER_ROOM_R
                    if f(pos.get("stop_price")) <= room_stop:
                        new_stop = min(new_stop, room_stop)
                else:
                    room_stop = entry + distance * RUNNER_ROOM_R
                    if f(pos.get("stop_price")) >= room_stop:
                        new_stop = max(new_stop, room_stop)
            if new_stop != f(pos.get("stop_price")):
                pos["stop_price"] = new_stop
                pos["trail_active"] = True

        # --- Time stop: no follow-through within the window ---
        elapsed = candle_ts_s - i(pos.get("opened_timestamp"))
        if (
            elapsed >= TIME_STOP_SECONDS
            and f(pos.get("mfe_r")) < TIME_STOP_MIN_MFE_R
        ):
            close_position(s, close, "TIME_STOP", now_s=candle_ts_s)
            return

        pos["last_checked_candle_ts"] = candle["t"]
        cursor = candle["t"]

    # --- Trend flip: HTF bias reversed against the runner ---
    # Applies only once the position is in its runner phase (TP1 taken):
    # the trade thesis was trend continuation, so a higher-timeframe
    # reversal closes the runner immediately instead of waiting for the
    # (now wider) trail to be hit.
    pos = s.get("position")
    if pos and pos.get("tp1_taken"):
        htf_bias = (ctx or {}).get("htf_bias")
        against = "DOWN" if side == "LONG" else "UP"
        if htf_bias == against:
            pos["trend_flip_exit"] = True
            event(
                s, "TREND_FLIP_EXIT", side=side, htf_bias=htf_bias,
                hold_extensions=i(pos.get("hold_extensions")),
            )
            close_position(s, price, "TREND_FLIP", now_s=ts_now)
            return

    # --- Max hold: 24h blocks, extendable while the trend cooperates ---
    pos = s.get("position")
    if not pos:
        return
    extensions = i(pos.get("hold_extensions"))
    deadline = i(pos.get("opened_timestamp")) + MAX_HOLD_SECONDS * (
        1 + extensions
    )
    if ts_now >= deadline:
        unrealized_r = (
            (price - entry) if side == "LONG" else (entry - price)
        ) / distance
        htf_bias = (ctx or {}).get("htf_bias")
        aligned = htf_bias == ("UP" if side == "LONG" else "DOWN")
        if (
            extensions < MAX_HOLD_EXTENSIONS
            and unrealized_r >= EXTENSION_MIN_R
            and aligned
        ):
            pos["hold_extensions"] = extensions + 1
            event(
                s, "MAX_HOLD_EXTENDED",
                extensions=pos["hold_extensions"],
                unrealized_r=round(unrealized_r, 3),
                htf_bias=htf_bias,
            )
        else:
            close_position(s, price, "MAX_HOLD_TIME", now_s=ts_now)


# ============================================================
# SIGNAL (dashboard-shaped) + DASHBOARD
# ============================================================

def make_signal(ctx, candidate, side_scores, status, notes):
    direction = candidate["side"] if candidate else "WAIT"
    score = candidate["score"] if candidate else max(
        side_scores.get("LONG", 0), side_scores.get("SHORT", 0)
    )
    reasons = []
    flags = []
    if candidate:
        bd = candidate["score_breakdown"]
        for key, value in bd.items():
            if value:
                reasons.append(f"{key}:{value:+d}")
        reasons.append(
            f"setup {candidate['setup']} / regime {candidate['regime']}"
        )
        flags.append("コストフィルター通過")
        if candidate.get("zone_room_r") is not None:
            flags.append(
                f"対向ゾーンまで {candidate['zone_room_r']:.2f}R"
            )
    structure = ctx["structure"]
    return {
        "direction": direction,
        "score": score,
        "long_score": side_scores.get("LONG", 0),
        "short_score": side_scores.get("SHORT", 0),
        "score_edge": abs(
            side_scores.get("LONG", 0) - side_scores.get("SHORT", 0)
        ),
        "rsi": round(ctx["rsi"], 3),
        "atr": round(ctx["atr"], 5),
        "ema9": ctx["ema9"],
        "ema21": ctx["ema21"],
        "trend_15m": ctx["trend_15m"],
        "trend_1h": ctx["trend_1h"],
        "trend_4h": ctx["trend_4h"],
        "trend_1d": ctx.get("trend_1d", "UNKNOWN"),
        "timestamp": iso_now(),
        "reference_price": ctx["price"],
        "previous_close": ctx["previous_close"],
        "reasons": reasons or ["明確な方向優位性なし"],
        "flags": flags,
        "bollinger": ctx["bollinger"],
        "fibonacci": ctx["fibonacci"],
        # V20 additions:
        "regime": ctx["regime"],
        "adx": round(ctx["adx"], 2),
        "atr_percentile": round(ctx["atr_percentile"], 1),
        "macd": {
            key: round(value, 4)
            for key, value in ctx["macd"].items()
        },
        "vwap": ctx["vwap"],
        "relative_volume": round(ctx["relative_volume"], 3),
        "htf_bias": ctx["htf_bias"],
        "structure_bias": structure["structure"],
        "support": structure["support"],
        "resistance": structure["resistance"],
        "premium": ctx["premium"],
        "setup": candidate["setup"] if candidate else None,
        "score_breakdown": (
            candidate["score_breakdown"] if candidate else {}
        ),
        "apex": ctx.get("apex"),
        "entry_status": status,
        "evaluation_notes": notes[-12:],
    }


def make_dashboard(s, price, funding, sig, status):
    pos = s.get("position")
    upnl_gross = unrealized(pos, price) if pos else 0.0
    upnl = unrealized_net(pos, price) if pos else 0.0
    marked_equity = s["equity"] + upnl

    initial = max(f(s["initial_equity"]), 0.01)

    s["peak_equity"] = max(
        f(s.get("peak_equity"), initial),
        marked_equity,
    )

    current_dd = current_drawdown_pct(s, marked_equity)

    s["max_drawdown_pct"] = max(
        f(s.get("max_drawdown_pct")),
        current_dd,
    )

    daily_start = max(f(s.get("daily_start_equity")), 0.01)
    daily_loss = max(
        0.0,
        (daily_start - marked_equity) / daily_start * 100.0,
    )

    trades = s["trades"]

    # Includes partial exits as individual realized trade records.
    pnls = [
        f(t.get("net_pnl", t.get("pnl")))
        for t in trades
    ]

    wins = sum(x > 0 for x in pnls)
    losses = sum(x < 0 for x in pnls)
    total_wins = sum(x for x in pnls if x > 0)
    total_losses = abs(sum(x for x in pnls if x < 0))

    history = s["equity_history"]
    history.append({
        "timestamp": iso_now(),
        "equity": s["equity"],
        "marked_equity": marked_equity,
        "price": price,
    })
    s["equity_history"] = history[-HISTORY_LIMIT:]

    position = dict(pos) if pos else None
    if position:
        position["unrealized_pnl"] = upnl
        position["unrealized_pnl_gross"] = upnl_gross

    metrics = {
        "closed_trades": len(trades),
        "wins": wins,
        "losses": losses,
        "win_rate": wins / len(trades) * 100 if trades else 0.0,
        "total_net_pnl": s["realized_pnl"],
        "average_trade": sum(pnls) / len(pnls) if pnls else 0.0,
        "average_win": total_wins / wins if wins else 0.0,
        "average_loss": total_losses / losses if losses else 0.0,
        "profit_factor": (
            total_wins / total_losses
            if total_losses > 0
            else (999.0 if total_wins > 0 else 0.0)
        ),
        "expectancy_per_trade": (
            sum(pnls) / len(pnls) if pnls else 0.0
        ),
    }

    return {
        "build": BUILD,
        "generated_at": iso_now(),
        "market_status": "OK",
        "price": price,
        "funding_rate": funding,
        "funding_rate_pct": funding * 100.0,
        "initial_equity": initial,
        "equity": s["equity"],
        "marked_equity": marked_equity,
        "realized_pnl": s["realized_pnl"],
        "unrealized_pnl": upnl,
        "unrealized_pnl_gross": upnl_gross,
        "net_pnl": marked_equity - initial,
        "net_pnl_pct": (marked_equity - initial) / initial * 100.0,
        "position": position,
        "open_position": position,
        "has_position": bool(position),
        "signal": {
            **sig,
            "entry_status": status,
            "paper_only": True,
            "live_trading_enabled": False,
        },
        "risk": {
            "daily_loss_pct": daily_loss,
            "daily_loss_limit_pct": DAILY_LOSS_LIMIT * 100,
            "daily_loss_lock": s["daily_loss_lock"],
            "daily_stop_count": i(s.get("daily_stop_count")),
            "drawdown_pct": current_dd,
            "current_drawdown_pct": current_dd,
            "max_drawdown_pct": s["max_drawdown_pct"],
            "drawdown_limit_pct": DD_HARD_PAUSE,
            "drawdown_pause_until": s["drawdown_pause_until"],
            "drawdown_lock": s["drawdown_pause_until"] > now_ts(),
            "consecutive_losses": s["consecutive_losses"],
            "consecutive_lock_until": s["consecutive_lock_until"],
            "consecutive_loss_lock": (
                s["consecutive_lock_until"] > now_ts()
            ),
            "leverage": LEVERAGE,
            "risk_per_trade_pct": RISK_PER_TRADE * 100,
            "min_margin_pct": MIN_MARGIN_FRACTION * 100,
            "max_margin_pct": MAX_MARGIN_FRACTION * 100,
            "paper_only": True,
            "live_trading_enabled": False,
        },
        "metrics": metrics,
        "closed_trades": len(trades),
        "win_rate": metrics["win_rate"],
        "trades": trades[-200:],
        "paper_trades": trades[-200:],
        "recent_trades": trades[-200:],
        "equity_history": s["equity_history"][-1000:],
        "events": s["events"][-100:],
        "stats_by_setup": s.get("stats_by_setup", {}),
        "stats_by_regime": s.get("stats_by_regime", {}),
        "timeframes": {
            "15m": {"direction": sig["trend_15m"]},
            "1h": {"direction": sig["trend_1h"]},
            "4h": {"direction": sig["trend_4h"]},
            "1d": {"direction": sig.get("trend_1d", "UNKNOWN")},
        },
        "indicators": {
            "rsi_15m": sig["rsi"],
            "atr": sig["atr"],
            "bollinger": sig["bollinger"],
            "adx": sig.get("adx"),
            "atr_percentile": sig.get("atr_percentile"),
            "macd": sig.get("macd"),
            "vwap": sig.get("vwap"),
            "relative_volume": sig.get("relative_volume"),
        },
        "fibonacci": sig["fibonacci"],
        "config": {
            "leverage": LEVERAGE,
            "risk_per_trade_pct": RISK_PER_TRADE * 100,
            "min_margin_pct": MIN_MARGIN_FRACTION * 100,
            "max_margin_pct": MAX_MARGIN_FRACTION * 100,
            "paper_only": True,
            "live_trading_enabled": False,
            "min_signal_score": MIN_SCORE,
            "min_score_edge": 0,
            "partial_tp_fraction": TP1_FRACTION,
            "tp2_fraction": TP2_FRACTION,
            "trail_atr": CHANDELIER_ATR,
            "runner_floor_r": RUNNER_FLOOR_R,
            "max_hold_extensions": MAX_HOLD_EXTENSIONS,
            "stop_atr_min": STOP_ATR_MIN,
            "stop_atr_max": STOP_ATR_MAX,
            "tp1_at_r": TP1_AT_R,
            "tp2_at_r": TP2_AT_R,
            "apex_enabled": APEX_ENABLED,
            "apex_live_setups": list(APEX_LIVE_SETUPS),
            "apex_channel": APEX_CHANNEL,
            "apex_er_min": APEX_ER_MIN,
            "apex_sl_hard_cap_pct": APEX_SL_HARD_CAP_PCT * 100,
            "apex_exit_donchian": APEX_EXIT_DONCHIAN,
            "apex_exit_chandelier_atr": APEX_EXIT_CHANDELIER_ATR,
            "apex_early_inval_4h_bars": APEX_EARLY_INVAL_4H_BARS,
            "apex_be_at_r": APEX_BE_AT_R,
            "apex_close_floor_arm_r": APEX_CLOSE_FLOOR_ARM_R,
            "apex_close_floor_lock_r": APEX_CLOSE_FLOOR_LOCK_R,
            "apex_cross_asset_enabled": APEX_CROSS_ASSET_ENABLED,
            "apex_cross_coins": list(APEX_CROSS_COINS),
            "apex_vol_target_risk_pct": APEX_VOL_TARGET_RISK_PCT * 100,
            "apex_vol_target_dd_threshold": APEX_VOL_TARGET_DD_THRESHOLD,
            "copy_traders": len(_copy_config_traders()),
            "copy_follow_source_exit": COPY_FOLLOW_SOURCE_EXIT,
            "consensus_traders": len(_consensus_config_traders()),
            "consensus_min_active": CONSENSUS_MIN_ACTIVE,
            "consensus_entry_ratio": CONSENSUS_ENTRY_RATIO,
            "consensus_exit_ratio": CONSENSUS_EXIT_RATIO,
            "consensus_min_pool": CONSENSUS_MIN_POOL,
            "shadow_enabled": SHADOW_ENABLED,
            "shadow_tp_r": SHADOW_TP_R,
        },
        "last_error": s.get("last_error"),
        "next_high_event": _next_high_event_payload(s),
        "event_risk": _event_risk_payload(s),
        "copy_trading": _copy_dashboard_payload(s),
        "consensus": _consensus_dashboard_payload(s),
        "trader_board": _trader_board_payload(s),
        "shadow": _shadow_dashboard_payload(s),
        "risk_monitor": _risk_monitor_payload(s),
        "entry_funnel": _entry_funnel_payload(s),
        "stage0": _stage0_ensure(s, marked_equity),
    }


# ============================================================
# MAIN
# ============================================================

def main():
    s = load_state()
    s["last_error"] = None

    try:
        market = fetch_market()
        price = market["price"]
        funding = market["funding"]
        premium = market["premium"]

        c15 = fetch_candles("15m", CANDLES_15M)
        c1 = fetch_candles("1h", CANDLES_1H)
        c4 = fetch_candles("4h", CANDLES_4H)
        c1d = fetch_candles("1d", CANDLES_1D)
        cross_4h = fetch_cross_asset_4h()

        ctx = build_context(
            c15, c1, c4, funding, premium, c1d=c1d, cross_4h=cross_4h
        )
        latest_candle = c15[-1]["t"]
        now = now_ts()

        # Economic calendar: refresh (daily, fail-open) and evaluate
        # the event-risk gate for this cycle.
        refresh_econ_calendar(s, now)
        ev_status = event_window_status(s, now)

        # Copy trading (Setup D): refresh source snapshots (entry
        # signals + source-exit checks below) and run the daily
        # re-evaluation. All fetches fail open.
        copy_signals = update_copy_tracking(s, now)
        reevaluate_copy_traders(s, now)

        # Consensus (Setup E): poll the ten-trader pool, aggregate
        # the current reading and run its daily re-evaluation. All
        # fetches fail open; an invalid reading blocks both E
        # entries and consensus-driven exits.
        consensus_now = update_consensus_tracking(s, now)
        reevaluate_consensus_traders(s, now)

        # Mark-to-market (net of exit costs) for risk state.
        pos = s.get("position")
        marked = s["equity"] + (
            unrealized_net(pos, price) if pos else 0.0
        )
        dd = refresh_risk_state(s, marked, now)

        # Copy positions follow their source: if the tracked trader
        # has closed or flipped away, exit now (house exits remain as
        # the backstop). Missing data never forces an exit.
        if COPY_FOLLOW_SOURCE_EXIT:
            _pos = s.get("position")
            if _pos and _pos.get("setup") == "D" \
                    and _pos.get("source_trader"):
                _src_side = copy_source_side(s, _pos)
                if _src_side != "UNKNOWN" \
                        and _src_side != _pos.get("side"):
                    event(
                        s, "COPY_SOURCE_EXIT",
                        trader=_pos.get("source_trader"),
                        source_side=_src_side,
                        position_side=_pos.get("side"),
                    )
                    close_position(
                        s, price, "COPY_SOURCE_EXIT", now_s=now
                    )

        # Consensus positions exit when the pool consensus breaks:
        # held side below 50% of positioned members, or the other
        # side at the 80% entry ratio. House exits (stop / staged
        # take-profit / trail) keep running as the backstop.
        _epos = s.get("position")
        if _epos and _epos.get("setup") == "E":
            _verdict = consensus_exit_reason(
                consensus_now, _epos.get("side")
            )
            if _verdict:
                event(
                    s, _verdict,
                    position_side=_epos.get("side"),
                    long_count=consensus_now.get("long_count"),
                    short_count=consensus_now.get("short_count"),
                    flat_count=consensus_now.get("flat_count"),
                )
                close_position(s, price, _verdict, now_s=now)

        # Shadow measurement (V20.9 G / H, V20.10 I): watchlist
        # tracking. Fully isolated -- reads only the candles
        # already fetched above plus the read-only context
        # snapshot (setup I) and writes only state["shadow"];
        # update_shadow guards its own errors.
        shadow_summary = update_shadow(s, c1, c4, c15, ctx)

        # REV ENGINE V1 (V20.16, shadow measurement only):
        # fully independent reversal engine in rev_engine.py.
        # Reads only the candles / market data already fetched
        # above and writes only state["rev"]; the call is
        # wrapped so a REV failure can never affect the house
        # cycle, and REV itself also guards its own errors.
        rev_summary = None
        try:
            import rev_engine

            rev_summary = rev_engine.update_rev(
                s, c15, c1, c4, market, ctx
            )
        except Exception as rev_exc:
            print("REV shadow skipped:", rev_exc)

        # REV ENGINE V2 (V20.17, shadow measurement only):
        # second, fully independent reversal engine in
        # rev_engine_v2.py. Reads only the candles / market
        # data already fetched above and writes only
        # state["rev2"]; REV V1 above is untouched and keeps
        # its own state["rev"]. The call is wrapped so a REV2
        # failure can never affect the house cycle.
        rev2_summary = None
        try:
            import rev_engine_v2

            rev2_summary = rev_engine_v2.update_rev2(
                s, c15, c1, c4, market, ctx
            )
        except Exception as rev2_exc:
            print("REV2 shadow skipped:", rev2_exc)

        # REV evaluation layer (V20.18, measurement only):
        # pure observer in rev_evaluation.py. Reads only the
        # REV V1 / V2 ledgers inside the state plus the
        # confirmed 15m candles already fetched above, and
        # writes only state["rev_eval"]; it never touches
        # detection logic, thresholds or any house state.
        # The call is wrapped so an evaluation failure can
        # never affect the house cycle.
        rev_eval_summary = None
        try:
            import rev_evaluation

            rev_eval_summary = rev_evaluation.update_eval(s, c15)
        except Exception as rev_eval_exc:
            print("REV evaluation skipped:", rev_eval_exc)

        had_position = bool(s.get("position"))

        if had_position:
            update_position_event_span(s, now)
            manage_position(s, c15, price, ctx, funding, now)

        if had_position and not s.get("position"):
            s["last_entry_candle"] = latest_candle

        # Re-mark after management for entry decisions.
        pos = s.get("position")
        marked = s["equity"] + (
            unrealized_net(pos, price) if pos else 0.0
        )
        dd = current_drawdown_pct(s, marked)

        risk_mult, allowed_setups = risk_controls(s, dd)
        candidate, side_scores, notes, all_candidates = evaluate_entry(
            ctx, allowed_setups
        )
        # V20.22: persist F zone-gate rejections as shadow
        # records (deduped per candle+side so a persisting
        # trigger is recorded once, not every cycle).
        _fz_keys = s.setdefault("f_zone_rejected_keys", [])
        for _rec in ctx.get("f_zone_rejected", []):
            _key = f"{latest_candle}:{_rec['side']}"
            if _key in _fz_keys:
                continue
            _fz_keys.append(_key)
            event(
                s, "F_ZONE_GATE_REJECTED",
                candle_ts=latest_candle, **_rec,
            )
        s["f_zone_rejected_keys"] = _fz_keys[-200:]
        funnel_notes = list(notes)
        for _cs in copy_signals:
            notes.append(
                f"COPY {_cs['kind']}: {_cs['label']} {_cs['side']}"
                f"（ラグ "
                f"{int(_cs['age_seconds']) if _cs['age_seconds'] is not None else '不明'}"
                f"秒、{'新鮮' if _cs['fresh'] else '鮮度切れ'}）"
            )

        _cons_side = consensus_entry_side(
            consensus_now, consensus_now.get("enabled_pool", 0)
        )
        if consensus_now.get("valid"):
            notes.append(
                f"CONSENSUS: LONG {consensus_now['long_count']} / "
                f"SHORT {consensus_now['short_count']} / "
                f"FLAT {consensus_now['flat_count']}"
                f"（建玉 {consensus_now['positioned']}名、"
                f"参入条件: {'成立 ' + _cons_side if _cons_side else '未達'}）"
            )

        status = "WAIT: シグナル条件未達"

        # V20.15 entry funnel markers: each branch of the chain
        # below records how far every setup got this cycle. The
        # markers change nothing about the chain itself.
        finfo = {"house": None, "E": None, "E_reason": None,
                 "D": None, "D_reason": None}
        _fresh_copy = next(
            (x for x in copy_signals if x["fresh"]), None
        )

        if s.get("position"):
            status = "保有中"
            finfo.update({"house": "position_open",
                          "E": "position_open", "D": "position_open"})
        elif s["daily_loss_lock"]:
            status = "日次停止中（損失/ストップ回数上限、UTC日付更新で解除）"
            finfo.update({"house": "risk_lock", "E": "risk_lock",
                          "D": "risk_lock"})
        elif s["drawdown_pause_until"] > now:
            remaining = (s["drawdown_pause_until"] - now) // 60
            status = f"DD休止中（残り{remaining}分）"
            finfo.update({"house": "dd", "E": "dd", "D": "dd"})
        elif s["consecutive_lock_until"] > now:
            remaining = (s["consecutive_lock_until"] - now) // 60
            status = f"連敗クールダウン中（残り{remaining}分）"
            finfo.update({"house": "risk_lock", "E": "risk_lock",
                          "D": "risk_lock"})
        elif now - s["last_close_ts"] < COOLDOWN_SECONDS:
            status = "クールダウン中"
            finfo.update({"house": "risk_lock", "E": "risk_lock",
                          "D": "risk_lock"})
        elif latest_candle == s["last_entry_candle"]:
            status = "同じ15分足での再エントリー防止"
            finfo.update({"house": "risk_lock", "E": "risk_lock",
                          "D": "risk_lock"})
        elif (
            candidate is not None
            and candidate.get("setup") == "H"
            and i(candidate.get("apex_4h_ts")) > 0
            and i(candidate.get("apex_4h_ts")) == i(s.get("last_apex_4h_candle"))
        ):
            status = "同じ4時間足での再エントリー防止（V21 APEX）"
            finfo.update({"house": "risk_lock", "E": "risk_lock",
                          "D": "risk_lock"})
        elif candidate is not None and ev_status["blocked"]:
            ev = ev_status["active_event"]
            status = (
                "イベント回避（EVENT_RISK）: "
                f"{ev.get('title')} の発表窓のため新規エントリー見送り"
            )
            notes.append(
                f"EVENT_RISK: {ev.get('title')}"
                f"（{ev.get('category')}）"
            )
            _cal = s["econ_calendar"]
            _key = f"{ev.get('title')}|{ev.get('ts')}"
            if _cal.get("last_block_key") != _key or \
                    now - i(_cal.get("last_block_log_ts")) \
                    >= ECON_BLOCK_LOG_INTERVAL_SECONDS:
                _cal["last_block_key"] = _key
                _cal["last_block_log_ts"] = now
                event(
                    s, "ENTRY_SKIPPED_EVENT_RISK",
                    event_title=ev.get("title"),
                    category=ev.get("category"),
                    event_ts=i(ev.get("ts")),
                    reason="EVENT_RISK",
                )
            finfo.update({"house": "event", "E": "event", "D": "event"})
        elif candidate is not None:
            mult = risk_mult
            if candidate["setup"] == "C":
                mult *= SETUP_C_RISK_MULT
            ok, message = open_position(
                s, candidate, latest_candle,
                risk_multiplier=mult, now_s=now,
            )
            status = message if ok else "エントリー見送り: " + message
            finfo.update({
                "house": "opened" if ok else "open_failed",
                "E": "priority", "D": "priority",
            })
        # Setup E entries: priority house A/B/C/F > E > D.
        # In V21.0 APEX mode, E/D stay active for measurement/dashboard
        # only so they do not preempt Setup H slots.
        elif not APEX_ENABLED and _cons_side and ev_status["blocked"]:
            status = (
                "イベント回避（EVENT_RISK）: "
                "合意信号も新規エントリー見送り"
            )
            finfo.update({"E": "event", "D": "event"})
        elif (
            not APEX_ENABLED
            and _cons_side
            and dd >= DD_HARD_PAUSE
            and not PAPER_NEVER_STOP
        ):
            status = "合意見送り: DDハードポーズ帯（30%以上）"
            finfo.update({"E": "dd", "D": "priority"})
        elif not APEX_ENABLED and _cons_side:
            cand_e, reason_e = _candidate_consensus(
                ctx, _cons_side, consensus_now
            )
            if cand_e is None:
                status = "合意見送り: " + str(reason_e)
                finfo.update({"E": "gate", "E_reason": str(reason_e),
                              "D": "priority"})
            else:
                ok, message = open_position(
                    s, cand_e, latest_candle,
                    risk_multiplier=risk_mult, now_s=now,
                )
                status = (
                    f"合意参入: トップトレーダー合意 "
                    f"{cand_e['consensus_ratio']:.0%} で"
                    f"{_cons_side}（セットアップE）"
                    if ok else "エントリー見送り: " + message
                )
                finfo.update({
                    "E": "opened" if ok else "open_failed",
                    "D": "priority",
                })
        elif not APEX_ENABLED and copy_signals and ev_status["blocked"]:
            status = (
                "イベント回避（EVENT_RISK）: "
                "コピー信号も新規エントリー見送り"
            )
            finfo.update({"D": "event"})
        elif (
            not APEX_ENABLED
            and copy_signals
            and dd >= DD_HARD_PAUSE
            and not PAPER_NEVER_STOP
        ):
            status = "コピー見送り: DDハードポーズ帯（30%以上）"
            finfo.update({"D": "dd"})
        elif not APEX_ENABLED and copy_signals:
            fresh = next(
                (x for x in copy_signals if x["fresh"]), None
            )
            if fresh is None:
                status = "コピー見送り: 信号の鮮度切れ（30分超）"
                finfo.update({"D": "gate",
                              "D_reason": "信号の鮮度切れ（30分超）"})
            else:
                cand_d, reason_d = _candidate_copy(
                    ctx, fresh["side"], fresh
                )
                if cand_d is None:
                    status = "コピー見送り: " + str(reason_d)
                    finfo.update({"D": "gate",
                                  "D_reason": str(reason_d)})
                else:
                    ok, message = open_position(
                        s, cand_d, latest_candle,
                        risk_multiplier=risk_mult, now_s=now,
                    )
                    status = (
                        f"コピー参入: {fresh['label']} の"
                        f"{fresh['side']}に追随（セットアップD）"
                        if ok else "エントリー見送り: " + message
                    )
                    finfo.update({
                        "D": "opened" if ok else "open_failed",
                    })
        elif APEX_ENABLED:
            ap = ctx.get("apex") or {}
            er_s = (
                f"{ap['er10_4h']:.2f}"
                if ap.get("er10_4h") is not None else "N/A"
            )
            cdirs = (ap.get("cross_asset") or {}).get("directions") or {}
            c_txt = (
                " / " + " ".join(f"{k}={v}" for k, v in cdirs.items())
                if cdirs else ""
            )
            status = (
                f"WAIT [V22 OMEGA]（1d={ap.get('trend_1d', 'UNKNOWN')} / "
                f"4h Don55 {f(ap.get('channel_low')):.0f}-"
                f"{f(ap.get('channel_high')):.0f} / "
                f"ATR拡張={'ON' if ap.get('atr_expanding') else 'OFF'} / "
                f"ER10={er_s}{c_txt}）"
            )
        else:
            status = (
                f"WAIT（LONG {side_scores.get('LONG', 0)} / "
                f"SHORT {side_scores.get('SHORT', 0)}、"
                f"必要スコア {MIN_SCORE}、レジーム {ctx['regime']}）"
            )

        # V20.15: entry funnel accounting for this cycle
        # (measurement only; the chain above is untouched).
        _entry_funnel_update(
            s, funnel_notes, all_candidates, candidate, finfo, dd,
            bool(ev_status["blocked"]), bool(s.get("position")),
            _cons_side, _fresh_copy,
        )

        sig = make_signal(ctx, candidate, side_scores, status, notes)
        sig["entry_status"] = status

        dashboard = make_dashboard(
            s, price, funding, sig, status
        )

        # REV ENGINE V1: fully separated shadow statistics in
        # data.json (no effect on any house section).
        try:
            import rev_engine

            dashboard["rev"] = rev_engine.dashboard_payload(s)
        except Exception:
            pass

        # REV ENGINE V2: fully separated shadow statistics in
        # data.json (no effect on any house section or on the
        # REV V1 section above).
        try:
            import rev_engine_v2

            dashboard["rev2"] = rev_engine_v2.dashboard_payload(s)
        except Exception:
            pass

        # REV evaluation layer: separated detection-quality /
        # profitability aggregates in data.json (no effect on
        # any house, REV V1 or REV V2 section).
        try:
            import rev_evaluation

            dashboard["rev_eval"] = (
                rev_evaluation.dashboard_payload(s)
            )
        except Exception:
            pass

        write_json(STATE_FILE, s)
        write_json(DATA_FILE, dashboard)

        print(
            f"BUILD: {BUILD}\n"
            f"PRICE: {price:.2f}\n"
            f"REGIME: {ctx['regime']} "
            f"ADX={ctx['adx']:.1f} "
            f"ATR_PCT={ctx['atr_percentile']:.0f}\n"
            f"SIGNAL: {sig['direction']} "
            f"score={sig['score']} "
            f"long={sig['long_score']} "
            f"short={sig['short_score']}\n"
            f"ENTRY: {status}\n"
            f"EVENT_RISK: {('BLOCKED: ' + str(ev_status['active_event'].get('title'))) if ev_status['blocked'] else 'clear'}\n"
            f"COPY: {len(copy_signals)} signal(s), "
            f"{sum(1 for x in copy_signals if x['fresh'])} fresh\n"
            f"CONSENSUS: LONG {consensus_now.get('long_count')} / "
            f"SHORT {consensus_now.get('short_count')} / "
            f"FLAT {consensus_now.get('flat_count')} "
            f"(pool {consensus_now.get('enabled_pool')}, "
            f"valid {consensus_now.get('valid')})\n"
            f"SHADOW (measurement only): "
            f"G closed {(shadow_summary or {}).get('G', {}).get('closed')} / "
            f"H closed {(shadow_summary or {}).get('H', {}).get('closed')}\n"
            f"EQUITY: {s['equity']:.4f}\n"
            f"REALIZED PNL: {s['realized_pnl']:.4f}\n"
            f"CLOSED RECORDS: {len(s['trades'])}\n"
            f"LEVERAGE: {LEVERAGE}x\n"
            f"EFFECTIVE RISK: {RISK_PER_TRADE * 100:.1f}%\n"
            f"PAPER ONLY: True\n"
            f"LIVE TRADING ENABLED: False"
        )

    except Exception as exc:
        s["last_error"] = f"{type(exc).__name__}: {exc}"

        old = read_json(DATA_FILE, {})
        if isinstance(old, dict) and old:
            old.update({
                "build": BUILD,
                "generated_at": iso_now(),
                "market_status": "ERROR",
                "last_error": s["last_error"],
            })
            write_json(DATA_FILE, old)

        write_json(STATE_FILE, s)
        print("ERROR:", s["last_error"])
        raise


if __name__ == "__main__":
    main()

    # ダッシュボード「チャート分析」用データの付加（表示専用）。
    # 取引ロジックとは無関係で、失敗してもペーパー取引に影響させない。
    try:
        import chart_data

        chart_data.main()
    except Exception as chart_exc:
        print("chart_data skipped:", chart_exc)
