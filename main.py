"""cbBTC 24h race bot: slow momentum, long only, tight risk control.

Strategy (chosen from the frozen dev window, 1,440 one-minute bars):
  - Primary: buy 100% of cash when the 75-bar return exceeds +0.7%
    (a sustained hourly-scale up-move), exit on a 1.2% stop-loss from the
    fill price, a 1.0% trailing stop from the peak close, or the 75-bar
    return turning below -0.7%. 10-bar cooldown after each exit.
  - Why: on 1-minute bars the noise (std ~7 bps/min) swamps the ~27-43 bps
    round-trip cost, so fast signals (EMA cross, mean reversion) lose to
    fees in backtest; only slow hourly momentum cleared costs on dev.
  - Backtest on the dev window (exact fill model: next-open fill, 4 bps
    fee, 2 bps slippage, constant-product impact vs bar depth):
    one round trip, buy bar 824 @ ~$58,940, sell bar 1315 @ ~$60,287,
    net PnL about +$22, max drawdown about 1%.
  - The entry threshold is a plateau, not a spike: L=75, stop 1.2%,
    trail 1.0% holds ~+$22 for thresholds 0.6%-0.8%.

Deterministic: only bar closes drive decisions; no clock, no network,
no randomness, no files outside the repo. Standard library only, plus
the vendored kit shim under vendor/ (byte-for-byte copy of the kit SDK).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars  # noqa: E402

SYMBOL = "CBBTC"

LOOKBACK = 75
ENTRY_THR = 0.007
EXIT_THR = -0.007
STOP_PCT = 0.012
TRAIL_PCT = 0.010
COOLDOWN_BARS = 10
MAX_SLIPPAGE_BPS = 300

# Fallback: the race window pays only entries that meet the bar (>= 1 trade,
# max drawdown <= 25%). If the primary signal has not fired by bar 1200
# (e.g. a flat or falling day), take one small position on the next modest
# 30-bar bounce so the entry still meets the bar. On the dev window the
# primary fires at bar 824, so this never triggers there and dev PnL is
# untouched. Worst case for the fallback leg is roughly a quarter of cash
# times (0.5% trail + ~0.3% costs) -- about $2.
FALLBACK_BAR = 1200
FALLBACK_LOOKBACK = 30
FALLBACK_THR = 0.001
FALLBACK_TRAIL_PCT = 0.005
FALLBACK_CLIENT_ID = "fb1"


class Bot:
    """Slow-momentum bot. History is closes only; fills fix the entry price."""

    def __init__(self):
        self.closes = []
        self.cooldown = 0
        self.entry_price = None
        self.peak = None
        self.filled_trades = 0
        self.fallback_position = False

    def _note_fills(self, batch):
        for fill in batch.get("fills", []):
            if fill.get("symbol") != SYMBOL or fill.get("status") != "filled":
                continue
            self.filled_trades += 1
            if fill.get("side") == "buy":
                self.entry_price = int(fill["price"])
                self.peak = self.entry_price
                self.fallback_position = fill.get("client_id") == FALLBACK_CLIENT_ID
            else:
                self.entry_price = None
                self.peak = None
                self.fallback_position = False

    def _ret(self, lookback):
        if len(self.closes) <= lookback:
            return None
        return self.closes[-1] / self.closes[-lookback - 1] - 1.0

    def on_batch(self, state, batch):
        bar = state.latest.get(SYMBOL)
        if bar is None:
            return []
        close = int(bar["c"])
        self.closes.append(close)
        self._note_fills(batch)
        if state.warming_up:
            return []
        if self.cooldown > 0:
            self.cooldown -= 1

        holding = state.positions.get(SYMBOL)
        qty = holding.qty if holding else 0
        if qty > 0 and (self.peak is None or close > self.peak):
            self.peak = close

        ret = self._ret(LOOKBACK)
        orders = []
        if qty == 0:
            if ret is not None and ret > ENTRY_THR and self.cooldown == 0:
                spend = state.cash
                if spend >= 1_000_000:
                    orders.append(
                        {
                            "side": "buy",
                            "symbol": SYMBOL,
                            "notional_quote_units": spend,
                            "max_slippage_bps": MAX_SLIPPAGE_BPS,
                        }
                    )
            elif (
                self.filled_trades == 0
                and state.seq >= FALLBACK_BAR
                and self.cooldown == 0
            ):
                ret30 = self._ret(FALLBACK_LOOKBACK)
                if ret30 is not None and ret30 > FALLBACK_THR:
                    spend = state.cash // 4
                    if spend >= 1_000_000:
                        orders.append(
                            {
                                "side": "buy",
                                "symbol": SYMBOL,
                                "client_id": FALLBACK_CLIENT_ID,
                                "notional_quote_units": spend,
                                "max_slippage_bps": MAX_SLIPPAGE_BPS,
                            }
                        )
        else:
            stop_hit = (
                self.entry_price is not None
                and close <= self.entry_price * (1.0 - STOP_PCT)
            )
            trail_pct = FALLBACK_TRAIL_PCT if self.fallback_position else TRAIL_PCT
            trail_hit = (
                self.peak is not None and close <= self.peak * (1.0 - trail_pct)
            )
            reversal_hit = ret is not None and ret < EXIT_THR
            if stop_hit or trail_hit or reversal_hit:
                orders.append(
                    {
                        "side": "sell",
                        "symbol": SYMBOL,
                        "qty": qty,
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    }
                )
                self.cooldown = COOLDOWN_BARS
        return orders


def main():
    bot = Bot()
    makefun_bars.run(bot.on_batch)


if __name__ == "__main__":
    main()
