# cbBTC 24h Race Bot — btc-race-24h-20261130-0200

A slow-momentum, long-only trading bot for Coinbase Wrapped BTC (cbBTC/USDC)
on 1-minute bars, entered in make.fun's "Race a BTC trading bot live for
24 hours" competition. Paper money only; nothing is traded for real.

## Strategy

- **Primary signal:** buy 100% of cash when the 75-bar (75-minute) return
  exceeds +0.7% — a sustained hourly-scale up-move.
- **Exits:** 1.2% stop-loss from the fill price, 1.0% trailing stop from the
  peak close, or the 75-bar return turning below −0.7%. 10-bar cooldown
  after each exit.
- **Fallback:** if no trade has filled by bar 1200 (a flat or falling day),
  take one small position (25% of cash) on the next modest 30-bar bounce
  (> +0.1%) with a tighter 0.5% trailing stop, so the entry still meets the
  race bar of at least 1 trade. On the dev window the primary fires at bar
  824, so the fallback never triggers there.

## Why this shape

On 1-minute bars the noise (std ≈ 7 bps/min) swamps the ≈ 27–43 bps
round-trip cost (4 bps fee + 2 bps slippage + constant-product impact).
In backtests on the frozen dev window with the exact fill model, fast
signals (EMA cross, mean reversion) lose heavily to fees, while slow
hourly momentum clears costs. The chosen parameters sit on a plateau, not
a spike: L=75, stop 1.2%, trail 1.0% holds ≈ +$22 net PnL for entry
thresholds 0.6%–0.8%.

## Dev-window backtest (exact fill model)

One round trip: buy bar 824 @ ≈ $58,940, sell bar 1315 @ ≈ $60,287.
Net PnL ≈ **+$22.03**, 2 trades, max drawdown ≈ 0.98%.

## Running

Standard library only (Python 3.13). The bot speaks
`agent-fun/bars-replay/v1` over stdin/stdout via the vendored kit shim
(`vendor/makefun_bars.py`, a byte-for-byte copy of the kit SDK):

```sh
python3 main.py
```

Grade locally with the kit CLI (process driver, no Docker needed):

```sh
node <kit>/cli/makefun.mjs grade-local --kit <kitdir> --bot <repo> --driver process
```

## Determinism

Decisions depend only on bar closes. No clock, no network, no randomness,
no files outside the repository.
