# STRATEGY.md — BTC Ledger bot

## How the bot decides

The bot trades ETH, SOL and RAY against BTC on 15-minute candles, one line per
candle, answering each line with exactly one decision (`hold`, `buy` or `sell`,
whole percent 20–100).

**Trend entry (slow, per asset).** Each asset keeps its last 48 closes (12 hours).
When an asset's close is above its 48-close simple moving average and the bot
holds none of it, it buys 33% of total holdings. 33% × 3 assets ≈ fully invested
when all three trends are up. The 12-hour window is slow on purpose: the kit's
one-candle momentum baseline trades ~440 times on the practice window and scores
0.62, because 15-minute noise plus the 0.3% fee per trade eats every small move.

**Trend exit (with hysteresis).** When an asset's close falls 3% below its
48-close SMA, the bot sells 100% of that position. The 3% gap stops the bot
from being shaken out by ordinary noise, and the exit is what protects the
score's drawdown term: in a falling market the bot sits in BTC instead of
riding the assets down.

**No other trading.** No mean reversion, no dip-buying, no trailing stop: a
2% equity trailing stop was tested and rejected — it re-entered immediately
after exiting (price was still above its SMA) and whipsawed into 215 trades
and a 0.69 practice score. No leverage, no shorting, no randomness, no
network calls. Every decision is a deterministic integer function of the
candles seen so far, so two runs give identical decisions.

## Ledger mirror

The bot mirrors the replay ledger exactly, in integers (pBTC): it knows its BTC
balance, each position's quantity, and each position's latest close, so it
always knows its total holdings. A buy's spend is checked against the BTC
balance minus other buys still waiting to fill, so it never issues an order
the replay would reject for insufficient BTC. An order decided on a line fills
at that asset's next candle open (0.3% fee); the bot resolves it when the
asset's next line arrives (only when it is exactly one step later, otherwise
the order was rejected and nothing changed).

## Backtests (practice window, 1–4 Dec 2026, exact replay of the ledger rules)

- This bot: score **1.0592 BTC**, final 1.0859 BTC, worst drawdown 2.46%, 3 trades.
- Buy-and-hold 33% each: 1.0544 (same window). Hold (never trade): 1.0000.
- Kit momentum baseline: 0.6209, 440 trades.
- On a synthetic bearish window (practice prices reversed, timestamps kept
  increasing): this bot scores 0.9782 — it stays mostly in BTC while
  buy-and-hold scores 0.8216 there.

Practice scores do not count toward the prizes; the final window (11–14 Dec
2026) is unseen. The design goal was a bot that captures a persistent
altcoin-vs-BTC uptrend while giving back little when the trend turns down.
