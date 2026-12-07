# BTC Ledger bot (make.fun, harness btc-ledger/v1).
# Strategy: slow trend rider with an exact ledger mirror.
#  - Per asset, buy 33% of total holdings when its close is above its 48-close
#    SMA (12h trend), sell 100% when its close falls 3% below that SMA.
#  - Optional equity trailing stop: sell everything when own equity falls TRAIL
#    below its peak (guards the score's drawdown term in a bearish window).
#  - Exact integer mirror of the replay ledger (fills at next open, 0.3% fee),
#    so the bot always knows its real BTC balance, positions and equity.
#  - Integer arithmetic only, no randomness, no network, stdlib only.
import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
WIN = 48            # SMA window in closes (48 x 15 min = 12 h)
BUY_PCT = 33        # % of total holdings per asset on entry
SELL_HYST = 97      # sell when close*100 < SMA*97 (3% below SMA)
TRAIL_PCT = None    # e.g. 98 -> sell all when equity < 98% of its peak; None = off


def after_fee(x):
    return (x * 9970) // 10000


class Asset:
    __slots__ = ("hist", "qty", "pending", "latest")

    def __init__(self):
        self.hist = []          # closes, last WIN
        self.qty = 0            # position, 10^-12 units
        self.pending = None     # (side, amount, t) amount: spend pBTC for buy, qty for sell
        self.latest = 0         # latest close, pBTC per unit


class Bot:
    def __init__(self, win=WIN, buy_pct=BUY_PCT, sell_hyst=SELL_HYST, trail_pct=TRAIL_PCT):
        self.win = win
        self.buy_pct = buy_pct
        self.sell_hyst = sell_hyst
        self.trail_pct = trail_pct
        self.assets = {}
        self.btc = PBTC
        self.peak = PBTC

    def _asset(self, name):
        a = self.assets.get(name)
        if a is None:
            a = Asset()
            self.assets[name] = a
        return a

    def equity(self):
        e = self.btc
        for a in self.assets.values():
            if a.qty > 0:
                e += (a.qty * a.latest) // PBTC
        return e

    def _waiting_buys(self):
        """pBTC already committed to buy orders still waiting to fill."""
        total = 0
        for a in self.assets.values():
            if a.pending is not None and a.pending[0] == "buy":
                total += a.pending[1]
        return total

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return '{"action":"hold"}'
        if not isinstance(c, dict):
            return '{"action":"hold"}'
        asset_name, t, open_, close = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        if not isinstance(asset_name, str) or type(t) is not int:
            return '{"action":"hold"}'
        if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
                and isinstance(close, str) and close.isascii() and close.isdigit()):
            return '{"action":"hold"}'
        if len(open_) > 20 or len(close) > 20:
            return '{"action":"hold"}'
        o, k = int(open_), int(close)
        a = self._asset(asset_name)
        # Resolve the order decided on this asset's previous line: it filled at
        # this candle's open only when this is the very next step.
        if a.pending is not None:
            side, amount, t0 = a.pending
            a.pending = None
            if t == t0 + STEP_MS:
                if side == "buy":
                    q = (after_fee(amount) * PBTC) // o
                    if q > 0:
                        self.btc -= amount
                        a.qty += q
                else:
                    gross = (amount * o) // PBTC
                    self.btc += after_fee(gross)
                    a.qty -= amount
        a.latest = k
        eq = self.equity()
        if eq > self.peak:
            self.peak = eq
        # Trailing stop on own equity (score's drawdown term): sell this asset
        # when equity has fallen below TRAIL_PCT% of its peak.
        if (self.trail_pct is not None and a.qty > 0 and a.pending is None
                and eq * 100 < self.peak * self.trail_pct):
            a.pending = ("sell", a.qty, t)
            return '{"action":"sell","pct":100}'
        a.hist.append(k)
        if len(a.hist) > self.win:
            del a.hist[0]
        if len(a.hist) < self.win:
            return '{"action":"hold"}'
        sma = sum(a.hist) // self.win
        if a.qty == 0 and a.pending is None and k > sma:
            waiting = self._waiting_buys()
            spend = (eq * self.buy_pct) // 100
            afford = ((self.btc - waiting) * 100) // eq if eq > 0 else 0
            pct = self.buy_pct if spend <= self.btc - waiting else afford
            if pct >= 20:
                spend = (eq * pct) // 100
                a.pending = ("buy", spend, t)
                return '{"action":"buy","pct":%d}' % pct
            return '{"action":"hold"}'
        if a.qty > 0 and a.pending is None and k * 100 < sma * self.sell_hyst:
            a.pending = ("sell", a.qty, t)
            return '{"action":"sell","pct":100}'
        return '{"action":"hold"}'


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(bot.decide(line) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
