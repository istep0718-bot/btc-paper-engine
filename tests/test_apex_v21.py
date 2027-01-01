#!/usr/bin/env python3
"""Unit & regression tests for BTC Paper Engine V21.0 APEX (Setup H)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import bot


def _make_trend_candles(count, start_price, step, interval_min, spread=200.0, vol=100.0, start_t=1_700_000_000_000):
    out = []
    px = start_price
    dt_ms = interval_min * 60_000
    for k in range(count):
        o = px
        c = px + step
        h = max(o, c) + spread * 0.5
        l = min(o, c) - spread * 0.5
        t = start_t + k * dt_ms
        out.append({
            "t": t,
            "T": t + dt_ms - 1,
            "o": o,
            "h": h,
            "l": l,
            "c": c,
            "v": vol,
            "n": 100,
        })
        px = c
    return out


class TestApexV21(unittest.TestCase):
    def test_owner_fixed_constraints_preserved(self):
        self.assertEqual(bot.LEVERAGE, 40.0)
        self.assertEqual(bot.MIN_MARGIN_FRACTION, 0.25)
        self.assertEqual(bot.MAX_MARGIN_FRACTION, 0.50)
        self.assertTrue(bot.PAPER_NEVER_STOP)
        self.assertTrue(bot.APEX_ENABLED)
        self.assertEqual(bot.APEX_LIVE_SETUPS, ("H",))

    def test_efficiency_ratio(self):
        # Monotonic linear move -> ER = 1.0
        vals = [100.0 + k * 5.0 for k in range(15)]
        self.assertAlmostEqual(bot.efficiency_ratio(vals, 10), 1.0, places=6)
        # Pure chop returning to start -> ER = 0.0
        chop = [100.0, 110.0, 100.0, 110.0, 100.0, 110.0, 100.0, 110.0, 100.0, 110.0, 100.0]
        self.assertAlmostEqual(bot.efficiency_ratio(chop, 10), 0.0, places=6)

    def test_macro_trend_1d(self):
        c1d_up = _make_trend_candles(80, 40000.0, 300.0, 1440, spread=400.0)
        c1d_dn = _make_trend_candles(80, 80000.0, -300.0, 1440, spread=400.0)
        self.assertEqual(bot.macro_trend_1d(c1d_up)[0], "UP")
        self.assertEqual(bot.macro_trend_1d(c1d_dn)[0], "DOWN")
        self.assertEqual(bot.macro_trend_1d(None)[0], "UNKNOWN")

    def test_candidate_h_long_breakout_and_sl_hard_cap(self):
        # Build clean uptrend with expanding volatility on final 4h bar
        c15 = _make_trend_candles(200, 48000.0, 10.0, 15, spread=100.0)
        c1 = _make_trend_candles(200, 45000.0, 25.0, 60, spread=200.0)
        c4 = _make_trend_candles(120, 40000.0, 50.0, 240, spread=300.0)
        # Make final 4h bar expand volatility and cleanly break prior 55-bar high
        prior_hi = max(x["h"] for x in c4[-56:-1])
        c4[-1]["h"] = prior_hi + 1600.0
        c4[-1]["l"] = prior_hi - 800.0
        c4[-1]["c"] = prior_hi + 1400.0
        c15[-1]["c"] = c4[-1]["c"]
        c1d = _make_trend_candles(80, 35000.0, 250.0, 1440, spread=500.0)

        ctx = bot.build_context(c15, c1, c4, funding=0.0001, premium=0.0, c1d=c1d)
        cand, reason = bot._candidate_h(ctx, "LONG")
        self.assertIsNotNone(cand, f"Expected LONG H candidate, got rejection: {reason}")
        self.assertEqual(cand["setup"], "H")
        self.assertEqual(cand["side"], "LONG")
        self.assertLessEqual(cand["sl_distance_pct"], bot.APEX_SL_HARD_CAP_PCT + 1e-9)
        self.assertAlmostEqual(cand["breakout_level"], prior_hi)

        # Counter-macro SHORT must be rejected
        cand_s, reason_s = bot._candidate_h(ctx, "SHORT")
        self.assertIsNone(cand_s)
        self.assertIn("日足マクロ不一致", reason_s)

        # Crowded funding must reject LONG
        ctx_crowd = bot.build_context(c15, c1, c4, funding=0.0005, premium=0.0, c1d=c1d)
        cand_c, reason_c = bot._candidate_h(ctx_crowd, "LONG")
        self.assertIsNone(cand_c)
        self.assertIn("Funding過熱", reason_c)

    def test_apex_early_breakout_fail_exit(self):
        s = bot.default_state()
        s["initial_equity"] = 1000.0
        s["equity"] = 1000.0
        s["peak_equity"] = 1000.0
        s["daily_start_equity"] = 1000.0

        t0 = 1_750_000_000_000
        cand = {
            "side": "LONG",
            "setup": "H",
            "regime": "TREND_UP",
            "score": 11,
            "score_breakdown": {"macro_1d": 3},
            "entry_price": 50000.0,
            "reference_price": 50000.0,
            "stop_price": 49200.0,
            "initial_stop_price": 49200.0,
            "risk_distance": 800.0,
            "targets": {"tp1_price": 51600.0, "tp2_price": 53200.0, "be_price": 50095.0},
            "breakout_level": 49900.0,
            "apex_4h_ts": t0,
            "apex_er10": 0.45,
            "apex_atr_4h": 500.0,
        }
        ok, _ = bot.open_position(s, cand, t0, risk_multiplier=1.0, now_s=t0 // 1000)
        self.assertTrue(ok)
        self.assertIsNotNone(s["position"])

        # Next 4h bar closes below breakout_level (49900) while above hard stop (49200)
        bar4_t = t0 + 240 * 60_000
        bar4_end = bar4_t + 240 * 60_000 - 1
        c4 = _make_trend_candles(30, 49000.0, 20.0, 240, spread=200.0, start_t=t0 - 29 * 240 * 60_000)
        c4.append({
            "t": bar4_t, "T": bar4_end,
            "o": 50000.0, "h": 50200.0, "l": 49600.0, "c": 49700.0, "v": 100.0, "n": 50,
        })
        c15 = [{
            "t": bar4_end - 15 * 60_000 + 1, "T": bar4_end,
            "o": 49800.0, "h": 49850.0, "l": 49650.0, "c": 49700.0, "v": 20.0, "n": 10,
        }]
        ctx = {"candles_4h": c4, "atr": 100.0}
        bot.manage_position(s, c15, 49700.0, ctx, funding=0.0, now_s=bar4_end // 1000)

        self.assertIsNone(s["position"])
        self.assertEqual(len(s["trades"]), 1)
        self.assertEqual(s["trades"][0]["exit_reason"], "EARLY_BREAKOUT_FAIL")

    def test_apex_dual_trail_and_breakeven(self):
        s = bot.default_state()
        s["initial_equity"] = 1000.0
        s["equity"] = 1000.0
        s["peak_equity"] = 1000.0
        s["daily_start_equity"] = 1000.0

        t0 = 1_750_000_000_000
        cand = {
            "side": "LONG",
            "setup": "H",
            "regime": "TREND_UP",
            "score": 11,
            "score_breakdown": {"macro_1d": 3},
            "entry_price": 50000.0,
            "reference_price": 50000.0,
            "stop_price": 49200.0,
            "initial_stop_price": 49200.0,
            "risk_distance": 800.0,
            "targets": {"tp1_price": 51600.0, "tp2_price": 53200.0, "be_price": 50095.0},
            "breakout_level": 49900.0,
            "apex_4h_ts": t0,
            "apex_er10": 0.50,
            "apex_atr_4h": 400.0,
        }
        ok, _ = bot.open_position(s, cand, t0, risk_multiplier=1.0, now_s=t0 // 1000)
        self.assertTrue(ok)

        # Price rallies +2.5R (to 52000) -> BE locks and Dual Trail lifts stop well above entry
        bar4_t = t0 + 240 * 60_000
        bar4_end = bar4_t + 240 * 60_000 - 1
        c4 = _make_trend_candles(30, 49500.0, 20.0, 240, spread=200.0, start_t=t0 - 29 * 240 * 60_000)
        c4.append({
            "t": bar4_t, "T": bar4_end,
            "o": 50000.0, "h": 52000.0, "l": 50000.0, "c": 51900.0, "v": 200.0, "n": 50,
        })
        c15 = [{
            "t": bar4_end - 15 * 60_000 + 1, "T": bar4_end,
            "o": 51500.0, "h": 52000.0, "l": 51400.0, "c": 51900.0, "v": 50.0, "n": 10,
        }]
        ctx = {"candles_4h": c4, "atr": 100.0}
        bot.manage_position(s, c15, 51900.0, ctx, funding=0.0, now_s=bar4_end // 1000)

        pos = s["position"]
        self.assertIsNotNone(pos)
        self.assertTrue(pos["be_moved"])
        self.assertTrue(pos["trail_active"])
        self.assertGreater(pos["stop_price"], 50095.0)
        self.assertEqual(pos["bars_4h"], 1)

    def test_season4_idempotent_reset(self):
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            sf = Path(td) / "state.json"
            old_state = {
                "season": 3,
                "equity": 877.87,
                "initial_equity": 1000.0,
                "peak_equity": 1000.57,
                "realized_pnl": -122.24,
                "max_drawdown_pct": 12.26,
                "trades": [{"net_pnl": -120.17}],
            }
            sf.write_text(json.dumps(old_state), encoding="utf-8")
            orig = bot.STATE_FILE
            bot.STATE_FILE = sf
            try:
                s1 = bot.load_state()
                self.assertEqual(s1["season"], 4)
                self.assertEqual(s1["equity"], 1000.0)
                self.assertEqual(s1["initial_equity"], 1000.0)
                self.assertEqual(s1["peak_equity"], 1000.0)
                self.assertEqual(s1["realized_pnl"], 0.0)
                self.assertEqual(s1["max_drawdown_pct"], 0.0)
                self.assertEqual(len(s1["trades"]), 1)
                self.assertEqual(bot.STAGE0_W2_STARTED_AT, "2027-01-01")

                # Persist modified Season 4 equity and reload -> must NOT reset again
                s1["equity"] = 1234.56
                s1["realized_pnl"] = 234.56
                sf.write_text(json.dumps(s1), encoding="utf-8")
                s2 = bot.load_state()
                self.assertEqual(s2["season"], 4)
                self.assertAlmostEqual(s2["equity"], 1234.56, places=2)
                self.assertAlmostEqual(s2["realized_pnl"], 234.56, places=2)
            finally:
                bot.STATE_FILE = orig


if __name__ == "__main__":
    unittest.main()
