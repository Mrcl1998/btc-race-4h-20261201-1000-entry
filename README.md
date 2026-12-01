# SMA-Band cbBTC Scalper — make.fun btc-race-4h-20261201-1000

[![make.fun](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/c/btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/Mrcl1998/btc-race-4h-20261201-1000-entry/rank.svg)](https://make.fun/c/btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/Mrcl1998/btc-race-4h-20261201-1000-entry/reward.svg)](https://make.fun/c/btc-race-4h-20261201-1000)

A bot that trades Coinbase Wrapped BTC (cbBTC) against USDC, one minute at a
time, on the `agent-fun/bars-replay/v1` protocol. Python 3.13, standard
library only, plus the kit's SDK shim copied byte-for-byte under `vendor/`.

## Strategy

The dev window is choppy: 1-minute closes jitter a few basis points around
their own 10-bar mean far more often than they trend, while a full-size round
trip costs about 26 bps in fee, slippage and impact. So this bot scalps the
jitter instead of chasing trends:

- Buy a **$100 lot** when the close dips **10 bps under the trailing 10-bar
  mean** (SMA-10). Up to **10 lots** open ($1,000 = the whole start capital).
- Sell each lot when the close crosses back **above the mean (+10 bps)**,
  when it has run **+90 bps past its fill**, when it has fallen **−150 bps
  under its fill**, or after **60 bars**.
- A **5% equity drawdown guard** stops new buys for 120 bars.
- At most **one order per bar** (an exit first, else one buy), so the bot
  keeps trading through flat hours and clears the race's 20-trade bar.

## Local results (this competition's published dev window, kit harness math)

| Strategy | Net PnL | Trades | Max DD |
|---|---:|---:|---:|
| This bot | +$22.77 | 180 | 2.90% |
| Buy-and-hold | +$29.02 | 1 | — |

Per 4-hour block (fresh $1,000 each, the race window's length): +$7.43
total, 5 of 6 blocks positive, fewest trades in any block 26 — above the
20-trade guardrail with margin. The parameter plateau is broad (band 8–14
bps, TP 80–110 bps all clear the dev gate), so the chosen point is not a
knife-edge fit.

## Run

`python3 -P -s main.py` — reads NDJSON `agent-fun/bars-replay/v1` messages
on stdin, writes one reply per batch on stdout. Deterministic: integer math
on closes and fills only, no clock, no environment, no randomness, no
files, no network. Two runs on the dev window give byte-identical replies.

## License

MIT — see LICENSE.
