#!/usr/bin/env python3
"""BTC Paper Engine - AI analysis module (READ-ONLY, display/analysis only).

Computes the "AI考察" (market commentary) for the dashboard from the
published dashboard data (docs/data.json: Hyperliquid candle snapshots,
engine signal and fibonacci levels) and writes a machine-readable
docs/analysis.json conforming to ANALYSIS_SCHEMA.md (schema_version 1.0).

This module:
  * reads price/dashboard data only,
  * has NO dependency on order placement, position management or the
    engine's signal generation (bot.py),
  * never sends orders and never touches state.json.

Future auto-trading modules may READ docs/analysis.json to obtain the
stance and reference limit levels. That integration is intentionally
NOT implemented here (design/receive-side only, per owner instruction;
the paper engine remains behind the Stage 0 gate).

Usage:
  python analysis_module.py --input docs/data.json --output docs/analysis.json
  python analysis_module.py --input https://.../data.json --output docs/analysis.json
"""
import argparse
import json
import math
import sys
import urllib.request
from datetime import datetime, timezone

SCHEMA_VERSION = "1.0"
MODULE_NAME = "btc-paper-analysis-module"
TIMEFRAMES = ["1h", "4h", "1d", "1w"]
TF_LABEL = {
    "1h": "超短期・1時間足",
    "4h": "短期・4時間足",
    "1d": "中期・日足",
    "1w": "長期・週足",
}
TF_WEIGHT = {"1h": 1, "4h": 2, "1d": 3, "1w": 2}


def ema(values, n):
    k = 2.0 / (n + 1)
    out = [values[0]]
    e = values[0]
    for v in values[1:]:
        e = v * k + e * (1 - k)
        out.append(e)
    return out


def atr_series(candles, n=14):
    trs = []
    for i, c in enumerate(candles):
        if i == 0:
            trs.append(c[2] - c[3])
        else:
            pc = candles[i - 1][4]
            trs.append(max(c[2] - c[3], abs(c[2] - pc), abs(c[3] - pc)))
    out = []
    a = sum(trs[:n]) / n if len(trs) >= n else None
    for i in range(len(trs)):
        if i >= n and a is not None:
            a = (a * (n - 1) + trs[i]) / n
        out.append(a if i >= n - 1 else None)
    return out


def pivots(candles, win=3):
    highs, lows = [], []
    for i in range(win, len(candles) - win):
        hi = all(candles[i - j][2] < candles[i][2] and candles[i + j][2] <= candles[i][2]
                 for j in range(1, win + 1))
        lo = all(candles[i - j][3] > candles[i][3] and candles[i + j][3] >= candles[i][3]
                 for j in range(1, win + 1))
        if hi:
            highs.append(candles[i][2])
        if lo:
            lows.append(candles[i][3])
    return highs, lows


def cluster(values, tol=0.006):
    out = []
    for v in sorted(values):
        if out and abs(v - out[-1]["price"]) / out[-1]["price"] < tol:
            last = out[-1]
            last["price"] = (last["price"] * last["count"] + v) / (last["count"] + 1)
            last["count"] += 1
        else:
            out.append({"price": v, "count": 1})
    return out


def median(xs):
    s = sorted(xs)
    return s[len(s) // 2] if s else None


def pct_rank(dist, v):
    if not dist:
        return None
    return sum(1 for x in dist if x <= v) / len(dist) * 100.0


def iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def analyze_tf(tf, candles, price):
    if len(candles) < 30:
        return None
    closes = [c[4] for c in candles]
    e20 = ema(closes, 20)
    e50 = ema(closes, min(50, len(closes) - 1))
    li = len(candles) - 1
    slope = e20[li] - e20[li - 3]
    if price > e50[li] and slope > 0:
        trend, trend_label, score = "up", "上昇", 1
    elif price < e50[li] and slope < 0:
        trend, trend_label, score = "down", "下降", -1
    else:
        trend, trend_label, score = "sideways", "横ばい", 0
    ats = atr_series(candles)
    atr_now = ats[li]
    atr_pct = (atr_now / price * 100.0) if atr_now else None
    atr_dist = [a / price * 100.0 for a in ats if a is not None]
    atr_pct_rank = pct_rank(atr_dist, atr_pct) if atr_pct is not None else None
    chg = [abs(candles[i][4] / candles[i - 1][4] - 1) * 100.0
           for i in range(1, len(candles))]
    med = median(chg)
    p75 = sorted(chg)[int(len(chg) * 0.75)] if chg else None
    highs, lows = pivots(candles)
    res_c = [x for x in cluster(highs) if x["price"] > price * 1.001]
    sup_c = [x for x in cluster(lows) if x["price"] < price * 0.999]
    res = min(res_c, key=lambda x: x["price"]) if res_c else None
    sup = max(sup_c, key=lambda x: x["price"]) if sup_c else None
    stance = "long" if score > 0 else ("short" if score < 0 else "wait")
    return {
        "trend": trend,
        "trend_label": trend_label,
        "stance": stance,
        "score": score,
        "candles": len(candles),
        "window_from": iso(candles[0][0]),
        "window_to": iso(candles[li][0]),
        "ema20": round(e20[li], 2),
        "ema50": round(e50[li], 2),
        "atr_pct": round(atr_pct, 4) if atr_pct is not None else None,
        "atr_percentile": round(atr_pct_rank, 1) if atr_pct_rank is not None else None,
        "expected_range_pct": {
            "typical": round(med, 4) if med is not None else None,
            "p75": round(p75, 4) if p75 is not None else None,
            "basis": "1本あたり変動率（絶対値）の中央値と75パーセンタイル",
        },
        "resistance": ({"price": round(res["price"], 2),
                        "source": f"{TF_LABEL[tf]}の過去の高値帯（{res['count']}回タッチ）",
                        "touches": res["count"]} if res else None),
        "support": ({"price": round(sup["price"], 2),
                     "source": f"{TF_LABEL[tf]}の過去の安値帯（{sup['count']}回タッチ）",
                     "touches": sup["count"]} if sup else None),
    }


def engine_levels(data, price):
    sig = data.get("signal") or {}
    fib = data.get("fibonacci") or {}
    res, sup = [], []
    if sig.get("resistance"):
        res.append({"price": sig["resistance"], "source": "エンジン算出の直近レジスタンス"})
    if sig.get("support"):
        sup.append({"price": sig["support"], "source": "エンジン算出の直近サポート"})
    for k, p in (fib.get("levels") or {}).items():
        src = (f"フィボナッチ {k}（スイング {fib.get('swing_low')}→"
               f"{fib.get('swing_high')}）")
        (res if p > price else sup).append({"price": p, "source": src})
    if fib.get("swing_high"):
        res.append({"price": fib["swing_high"], "source": "直近スイングハイ"})
    if fib.get("swing_low"):
        sup.append({"price": fib["swing_low"], "source": "直近スイングロー"})
    return res, sup


def nearest(cands, price, above):
    filt = [c for c in cands if (c["price"] > price * 1.0005 if above
                                 else c["price"] < price * 0.9995)]
    if not filt:
        return None
    best = min(filt, key=lambda c: c["price"]) if above else max(filt, key=lambda c: c["price"])
    return {"price": round(best["price"], 2), "source": best["source"]}


def build(data):
    price = data.get("price")
    chart = (data.get("chart") or {}).get("timeframes") or {}
    tfs = {}
    for tf in TIMEFRAMES:
        candles = (chart.get(tf) or {}).get("candles") or []
        a = analyze_tf(tf, candles, price)
        if a:
            tfs[tf] = a
    score = sum(tfs[tf]["score"] * TF_WEIGHT[tf] for tf in tfs)
    max_score = sum(TF_WEIGHT[tf] for tf in tfs)
    overall = "long" if score >= 3 else ("short" if score <= -3 else "wait")
    # nearest levels across engine + fib + 4h/1d clusters
    res_c, sup_c = engine_levels(data, price)
    for tf in ("4h", "1d"):
        a = tfs.get(tf)
        if a:
            if a["resistance"]:
                res_c.append({"price": a["resistance"]["price"], "source": a["resistance"]["source"]})
            if a["support"]:
                sup_c.append({"price": a["support"]["price"], "source": a["support"]["source"]})
    nres = nearest(res_c, price, above=True)
    nsup = nearest(sup_c, price, above=False)
    # take-profit target: the nearest level at least one typical 4h move
    # away from the current price. A level the price is already sitting on
    # (e.g. an engine support 0.04% below price) is not a usable target, so
    # it is skipped on purpose and the basis text says so. Falls back to
    # the plain nearest level when nothing is far enough away.
    med4h = tfs["4h"]["expected_range_pct"]["typical"] if tfs.get("4h") else None
    min_gap = (med4h / 100.0) if med4h else 0.005
    tp_sup = nearest([c for c in sup_c if c["price"] < price * (1 - min_gap)],
                     price, above=False) or nsup
    tp_res = nearest([c for c in res_c if c["price"] > price * (1 + min_gap)],
                     price, above=True) or nres
    tp_rule = (f"利確目安＝現在値から短期・4時間足の想定変動幅（中央値 "
               f"{med4h:.2f}%）以上離れた最初の水準" if med4h
               else "利確目安＝現在値から0.5%以上離れた最初の水準")
    breakdown = [{
        "timeframe": tf,
        "trend": tfs[tf]["trend"],
        "trend_label": tfs[tf]["trend_label"],
        "stance": tfs[tf]["stance"],
        "weight": TF_WEIGHT[tf],
    } for tf in TIMEFRAMES if tf in tfs]
    agree = [b for b in breakdown if b["stance"] == overall]
    reason_parts = [f"{TF_LABEL[b['timeframe']]}は{b['trend_label']}" for b in breakdown]
    reason = "、".join(reason_parts) + f"。加重スコア {score:+d}（閾値 ±3）で総合は " + \
        {"long": "ロング", "short": "ショート", "wait": "待ち"}[overall] + "。"
    if overall == "long":
        rec = {"side": "long",
               "entry": nsup["price"] if nsup else None,
               "take_profit": tp_res["price"] if tp_res else None,
               "basis": (f"押し目買い目安＝直近サポート {nsup['source']}" if nsup else "")
                        + (f" / {tp_rule} {tp_res['source']}" if tp_res else ""),
               "note": "参考目安（表示専用）。発注には接続していない。"}
        scenarios = {"primary": rec}
    elif overall == "short":
        rec = {"side": "short",
               "entry": nres["price"] if nres else None,
               "take_profit": tp_sup["price"] if tp_sup else None,
               "basis": (f"戻り売り目安＝直近抵抗線 {nres['source']}" if nres else "")
                        + (f" / {tp_rule} {tp_sup['source']}" if tp_sup else ""),
               "note": "参考目安（表示専用）。発注には接続していない。"}
        scenarios = {"primary": rec}
    else:
        rec = {"side": "wait", "entry": None, "take_profit": None,
               "basis": "様子見のため単一の指値は出さず、上下両シナリオを併記する。",
               "note": "参考目安（表示専用）。発注には接続していない。"}
        scenarios = {
            "primary": rec,
            "long_on_breakout": {"side": "long",
                                 "breakout_above": nres["price"] if nres else None,
                                 "take_profit": None,
                                 "basis": f"抵抗線 {nres['source']} の上抜け" if nres else ""},
            "long_on_dip": {"side": "long",
                            "dip_to": nsup["price"] if nsup else None,
                            "basis": f"サポート {nsup['source']} までの下落" if nsup else ""},
            "short_on_rally": {"side": "short",
                               "entry": nres["price"] if nres else None,
                               "take_profit": tp_sup["price"] if tp_sup else None,
                               "basis": "抵抗線付近での戻り売り目安"},
        }
    confidence = {
        "agreement_ratio": round(abs(score) / max_score, 3) if max_score else None,
        "agreeing_timeframes": [b["timeframe"] for b in agree],
        "summary": (f"{len(breakdown)}時間軸中 {len(agree)} 軸が総合スタンスと一致。"
                    "この値は時間軸間の一致度という機械的な指標であり、予測の的中確率ではない。"),
    }
    windows = {tf: {"candles": tfs[tf]["candles"],
                    "from": tfs[tf]["window_from"], "to": tfs[tf]["window_to"]}
               for tf in tfs}
    return {
        "schema_version": SCHEMA_VERSION,
        "module": MODULE_NAME,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_source": "docs/data.json (Hyperliquid candleSnapshot + engine signal/fibonacci)",
        "data_generated_at": data.get("generated_at"),
        "data_window": {"timeframes": windows},
        "price": price,
        "regime": (data.get("signal") or {}).get("regime"),
        "stance": {
            "overall": overall,
            "label": {"long": "ロング（買い目線）", "short": "ショート（売り目線）",
                      "wait": "待ち（様子見）"}[overall],
            "weighted_score": score,
            "threshold": 3,
            "reason": reason,
            "breakdown": breakdown,
        },
        "timeframes": tfs,
        "nearest_levels": {"resistance": nres, "support": nsup},
        "recommended_limits": scenarios["primary"],
        "scenarios": scenarios,
        "confidence": confidence,
        "disclaimer": ("AI考察は実データからの機械計算による表示専用の参考情報であり、"
                       "断定・利益の約束ではない。エンジンの発注・シグナル生成には接続していない。"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="data.json path or URL")
    ap.add_argument("--output", required=True, help="analysis.json output path")
    args = ap.parse_args()
    if args.input.startswith("http://") or args.input.startswith("https://"):
        with urllib.request.urlopen(args.input, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
    else:
        with open(args.input, encoding="utf-8") as fh:
            data = json.load(fh)
    out = build(data)
    with open(args.output, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2, sort_keys=True)
    print(f"wrote {args.output}: stance={out['stance']['overall']} "
          f"score={out['stance']['weighted_score']:+d} price={out['price']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
