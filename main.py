"""SMA-band scalp bot for the make.fun BTC scalp race (btc-race-4h-20261201-1000).

Trades Coinbase Wrapped BTC (cbBTC) against USDC on 1-minute bars, long only,
$1,000 paper start, one order per bar at most. Pure standard library plus the
kit's Python SDK shim, vendored byte-for-byte under vendor/.

Idea (from the dev window's own behaviour): 1-minute cbBTC closes jitter a few
basis points around their own 10-bar mean far more often than they trend, while
a full-size round trip costs about 26 bps in fee, slippage and impact. So the
bot scalps the jitter instead of chasing trends: it buys small $100 lots when
the close dips 10 bps under the trailing 10-bar mean, and sells each lot when
the close crosses back above the mean (+10 bps), when it has run 90 bps past
its fill, when it has fallen 150 bps under its fill, or after 60 bars. Lots
are small and many (up to 10 open) so the bot keeps trading through flat
hours and clears the 20-trade bar on a 4-hour race window.

All decisions are integer math on the closes and fills the harness sends;
no clock, no environment, no randomness, no files, no network. Same data
gives the same orders, byte for byte.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
BPS = 10_000

# --- strategy parameters (grid-searched on the kit's published dev window) ---
BAND_BPS = 10          # buy when close <= SMA10 * (1 - BAND); sell back above SMA10 * (1 + BAND)
TP_BPS = 90            # take profit vs the lot's actual fill price
SL_BPS = 150           # stop loss vs the lot's actual fill price
MAX_HOLD_BARS = 60     # time exit, in bars since the lot's fill
LOT_UNITS = 100_000_000  # $100 per buy (the race's minimum buy notional)
MAX_LOTS = 10          # at most $1,000 deployed, i.e. the whole start capital
SMA_BARS = 10
DD_GUARD_BPS = 500     # equity 5% under its peak: stop buying for 120 bars
DD_PAUSE_BARS = 120
MAX_SLIPPAGE_BPS = 500  # 5%: far above any 1-minute move on the dev window


class Scalper:
    """Keeps the closes, the open lots and the drawdown guard."""

    def __init__(self):
        self.closes = []          # int closes, price_scale 5, in bar order
        self.lots = []            # [qty, fill_price, fill_bar] in fill order
        self.pending_sells = {}   # client_id -> lot object (list) it sells
        self.peak_equity = 0      # highest equity seen, quote units
        self.pause_until = -1     # bar seq before which no buys

    def apply_fills(self, batch):
        """Fold this batch's fills into the lots. Runs before deciding."""
        for fill in batch.get("fills", []):
            if fill.get("status") != "filled":
                self.pending_sells.pop(fill.get("client_id"), None)
                continue
            qty = int(fill["qty"])
            price = int(fill["price"])
            if fill.get("side") == "buy":
                self.lots.append([qty, price, batch["seq"]])
            else:
                lot = self.pending_sells.pop(fill.get("client_id"), None)
                if lot is not None and lot in self.lots:
                    self.lots.remove(lot)
                elif qty > 0:
                    # Fallback: drop the oldest lot holding at least this much.
                    remaining = qty
                    while remaining > 0 and self.lots:
                        take = min(remaining, self.lots[0][0])
                        self.lots[0][0] -= take
                        remaining -= take
                        if self.lots[0][0] == 0:
                            self.lots.pop(0)

    def mean10(self):
        """Mean of the last SMA_BARS closes, as a float (exact int sum first)."""
        window = self.closes[-SMA_BARS:]
        return sum(window) / len(window)

    def decide(self, state, batch):
        """One order at most per batch: an exit first, else one buy."""
        seq = batch["seq"]
        # A minute the recorder missed carries no CBBTC bar: nothing to decide
        # on, and the stale close must not enter the mean a second time.
        if not any(bar.get("symbol") == SYMBOL for bar in batch.get("bars", [])):
            return []
        close = int(state.close(SYMBOL))
        self.closes.append(close)
        if len(self.closes) < SMA_BARS:
            return []
        if state.equity > self.peak_equity:
            self.peak_equity = state.equity
        mean = self.mean10()

        # Exits, oldest lot first; a single exit per batch.
        for lot in list(self.lots):
            qty, entry, bar = lot
            if (
                close * BPS >= entry * (BPS + TP_BPS)
                or close * BPS <= entry * (BPS - SL_BPS)
                or seq - bar >= MAX_HOLD_BARS
                or close >= mean * (1 + BAND_BPS / BPS)
            ):
                order = {
                    "side": "sell",
                    "symbol": SYMBOL,
                    "qty": qty,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }
                cid = state.client_id()
                order["client_id"] = cid
                self.pending_sells[cid] = lot
                return [order]

        # Entries: one $100 lot when the close sits under the band.
        if seq < self.pause_until:
            return []
        if state.equity * BPS <= self.peak_equity * (BPS - DD_GUARD_BPS):
            self.pause_until = seq + DD_PAUSE_BARS
            return []
        if len(self.lots) >= MAX_LOTS:
            return []
        if state.cash < LOT_UNITS:
            return []
        if close * BPS <= mean * (BPS - BAND_BPS):
            return [
                {
                    "side": "buy",
                    "symbol": SYMBOL,
                    "notional_quote_units": LOT_UNITS,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }
            ]
        return []


BOT = Scalper()


def on_batch(state, batch):
    if state.warming_up:
        return []
    BOT.apply_fills(batch)
    return BOT.decide(state, batch)


makefun_bars.run(on_batch)
