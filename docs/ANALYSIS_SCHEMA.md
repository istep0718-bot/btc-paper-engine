# analysis.json スキーマ仕様

- ファイル: `docs/analysis.json`（GitHub Pages で公開）
- 生成: `analysis_module.py`（リポジトリ直下）— 価格データの読み取り専用モジュール。
  エンジン（bot.py）の発注・シグナル生成コードへの依存はなく、state.json には触れない。
- 更新: GitHub Actions（btc-paper.yml）が bot 実行後にモジュールを実行し、
  `docs/data.json` と一緒にコミットする（15分間隔）。
- 位置づけ: ダッシュボード（docs/index.html）はこのJSONの「読み手の1つ」。
  将来の自動売買モジュールも、同じJSONを読むだけでスタンスと参考指値を取り込める。
  **現時点では発注系への接続は行っていない**（ペーパー専用・Stage 0ゲート前提）。

## バージョニング方針

- `schema_version` はセマンティックに管理する（現在 `"1.0"`）。
- 後方互換を壊す変更（フィールド削除・型変更・意味変更）ではメジャー版を上げる。
- フィールド追加のみの変更はマイナー版を上げる。読み手は未知フィールドを無視すること。

## フィールド定義（version 1.0）

| フィールド | 型 | 説明 |
|---|---|---|
| `schema_version` | string | スキーマ版（例 `"1.0"`） |
| `module` | string | 生成モジュール名（`btc-paper-analysis-module`） |
| `generated_at` | string (ISO 8601, UTC) | analysis.json の生成時刻 |
| `data_source` | string | 入力データの説明 |
| `data_generated_at` | string | 入力 data.json の生成時刻 |
| `data_window.timeframes.<tf>` | object | 各時間軸の対象期間 `{candles, from, to}` |
| `price` | number | 分析時点の BTC 価格 (USD) |
| `regime` | string \| null | エンジン判定レジーム（RANGE / TREND_UP / TREND_DOWN / HIGH_VOLATILITY 等） |
| `stance.overall` | string | 総合スタンス: `long` / `short` / `wait` |
| `stance.label` | string | 日本語ラベル |
| `stance.weighted_score` | number | 時間軸スコアの加重合計（重み: 1h=1, 4h=2, 1d=3, 1w=2） |
| `stance.threshold` | number | long/short 判定の閾値（絶対値、現在 3） |
| `stance.reason` | string | 判定根拠の一文（どの時間軸がどうだったか） |
| `stance.breakdown[]` | array | 時間軸別の内訳 `{timeframe, trend, trend_label, stance, weight}` |
| `timeframes.<tf>.trend` | string | `up` / `down` / `sideways`（EMA20/50 と傾きから機械判定） |
| `timeframes.<tf>.trend_label` | string | 上昇 / 下降 / 横ばい |
| `timeframes.<tf>.stance` | string | その時間軸単独の見方: `long` / `short` / `wait` |
| `timeframes.<tf>.score` | number | +1 / 0 / -1 |
| `timeframes.<tf>.candles` | number | 使用したローソク足本数 |
| `timeframes.<tf>.window_from/to` | string | 対象期間 |
| `timeframes.<tf>.ema20 / ema50` | number | 指数平滑移動平均 |
| `timeframes.<tf>.atr_pct` | number \| null | ATR(14) の対価格比 (%) |
| `timeframes.<tf>.atr_percentile` | number \| null | 同期間 ATR 分布における現在値のパーセンタイル |
| `timeframes.<tf>.expected_range_pct.typical` | number \| null | 1本あたり変動率（絶対値）の中央値 (%) |
| `timeframes.<tf>.expected_range_pct.p75` | number \| null | 同 75 パーセンタイル (%) |
| `timeframes.<tf>.resistance` | object \| null | 直近抵抗帯 `{price, source, touches}`（ピボット・クラスタ由来） |
| `timeframes.<tf>.support` | object \| null | 直近支持帯 `{price, source, touches}` |
| `nearest_levels.resistance` | object \| null | 全候補（エンジン算出・フィボナッチ・4h/日足クラスタ）中の最寄り抵抗 `{price, source}` |
| `nearest_levels.support` | object \| null | 同・最寄り支持 |
| `recommended_limits` | object | 参考指値（下記） |
| `scenarios` | object | スタンス別シナリオ（wait の場合は上下両建てを含む） |
| `confidence.agreement_ratio` | number | \|加重スコア\| / 最大スコア（時間軸の一致度。**的中確率ではない**） |
| `confidence.agreeing_timeframes` | array | 総合スタンスと一致した時間軸 |
| `confidence.summary` | string | 一致度の説明文 |
| `disclaimer` | string | 表示専用・非断定の注意書き |

### recommended_limits

| フィールド | 型 | 説明 |
|---|---|---|
| `side` | string | `long` / `short` / `wait`（総合スタンスと一致） |
| `entry` | number \| null | エントリー目安価格。long=押し目（直近サポート付近）、short=戻り売り（直近抵抗線付近）、wait=null |
| `take_profit` | number \| null | 利確目安。long=直近抵抗線、short=直近サポート、wait=null |
| `basis` | string | どの水準から導いたかの根拠 |
| `note` | string | 参考目安・表示専用である旨 |

wait の場合は `scenarios.long_on_breakout`（抵抗線の上抜け水準）、
`scenarios.long_on_dip`（サポートまでの下落水準）、
`scenarios.short_on_rally`（戻り売り目安）を併記する。

## 読み手への注意

- 価格水準はすべて実データ（Hyperliquid ローソク足、エンジン算出の支持・抵抗、
  フィボナッチ）からの機械計算であり、将来の値動きを保証しない。
- `generated_at` と `data_generated_at` を確認し、古いJSONを新鮮な分析として扱わないこと。
- 本JSONは表示・分析専用。発注に使う場合は Stage 0 ゲート等の別途承認プロセスを経ること
  （本スキーマは受け口の設計のみを提供する）。
