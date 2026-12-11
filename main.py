# BTC Ledger bot: slow trend follower in BTC-quoted 15-minute candles.
#
# Idea: the score is final BTC times (1 - worst drawdown), and every trade
# pays 0.3%, so the bot trades rarely and only on a confirmed uptrend
# against BTC. Most of the time it sits in BTC (score anchor 1.0) and only
# takes alt exposure when the trend is strong; it exits fast when the trend
# turns, which caps the drawdown the score multiplies by.
#
# Rules, in order, per asset line:
#   1. Exit a held position when its close falls 0.5% below its 24-hour
#      simple moving average, or 2% below the price it was bought at
#      (stop-loss). Both exits sell the whole position.
#   2. Enter only when the close is above the 24-hour SMA for 2 candles in
#      a row AND the SMA itself is rising over the last 3 hours, so a bounce
#      inside a downtrend does not trigger a buy.
#   3. Buy 30% of total holdings per entry, at most 3 assets at once, and
#      wait 4 bars after a sell before re-entering the same asset.
#   4. Eligibility insurance: the entry needs at least one filled trade, so
#      if nothing has filled by line 600 (about two thirds of the window),
#      buy 20% of the current asset once; the normal exit rules manage it.
#
# The bot mirrors the replay ledger internally (BTC balance, quantities,
# pending orders) so it can size every order as a percent of total holdings
# E, exactly as the grader computes it. All decisions use integer math on
# the pBTC prices; there is no randomness, no clock, and no float anywhere
# in a decision, so two runs answer every line identically.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON object per line on stdin,
# exactly one JSON decision per line on stdout, nothing else either way.
#   in:  {"asset":"ETH","t":<close ms>,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
#   out: {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}, N a whole number 20..100
# Standard library only. Runs under `python3 -P -s main.py`.

import json
import sys

PBTC = 10 ** 12            # pBTC per BTC; the bot starts with 1 BTC
STEP_MS = 15 * 60_000      # one candle
BPS = 10_000               # basis points
FEE_BPS = 30               # 0.3% per trade

SMA_N = 96                 # 24 hours of 15-minute candles
ENTER_BPS = 0              # buy when close is above the SMA
EXIT_BPS = 50              # sell when close is 0.5% below the SMA
STOP_BPS = 200             # sell when close is 2% below the entry price
BUY_PCT = 30               # percent of total holdings per entry
COOL_BARS = 4              # bars to wait after a sell before re-entering
MAX_POS = 3                # most assets held at once
RISE_BARS = 12             # the SMA must be rising over this many bars
CONFIRM_BARS = 2           # consecutive closes above the SMA to enter
FORCE_LINE = 600           # lines seen before the eligibility buy fires
FORCE_PCT = 20             # size of the eligibility buy


def value(qty, price):
    """pBTC that qty (in 10^-12 units) is worth at price (pBTC per unit)."""
    return (qty * price) // PBTC


def after_fee(amount):
    """Amount left after the 0.3% fee."""
    return (amount * (BPS - FEE_BPS)) // BPS


class LedgerBot:
    def __init__(self):
        self.btc = PBTC
        self.qty = {}          # asset -> quantity in 10^-12 units
        self.latest = {}       # asset -> latest close (pBTC per unit)
        self.hist = {}         # asset -> list of closes, oldest first
        self.pend = {}         # asset -> (side, amount, t); buy: spend, sell: qty
        self.entry_price = {}  # asset -> open price the position filled at
        self.cool_until = {}   # asset -> earliest t to re-enter
        self.above_count = {}  # asset -> consecutive closes above the SMA
        self.filled_trade = False
        self.force_outstanding = False
        self.force_asset = None
        self.lines_seen = 0

    def _apply_fill(self, asset, line):
        """Settle this asset's pending order if this line is its next step.

        A pending order fills at this candle's open. When the line is later
        than the next step the order was rejected (no candle) and nothing
        changed; the pending entry is dropped either way.
        """
        p = self.pend.get(asset)
        if p is None:
            return
        side, amount, t0 = p
        if line["t"] != t0 + STEP_MS:
            del self.pend[asset]
            # A rejected order must not strand the eligibility insurance:
            # if this was the force buy, clear it so the bot retries on a
            # later line instead of giving up its only trade forever.
            if asset == self.force_asset:
                self.force_outstanding = False
                self.force_asset = None
            return
        open_ = int(line["open"])
        if side == "buy":
            q = (after_fee(amount) * PBTC) // open_
            if q > 0:
                self.btc -= amount
                self.qty[asset] = self.qty.get(asset, 0) + q
                self.entry_price[asset] = open_
                self.filled_trade = True
        else:
            gross = value(amount, open_)
            self.btc += after_fee(gross)
            self.qty[asset] = self.qty.get(asset, 0) - amount
            if self.qty.get(asset, 0) <= 0:
                self.qty.pop(asset, None)
                self.entry_price.pop(asset, None)
            self.filled_trade = True
        del self.pend[asset]
        if asset == self.force_asset:
            self.force_outstanding = False
            self.force_asset = None

    def equity(self):
        """Total holdings E: BTC plus every position at its latest close.

        A pending buy's spend has already left the BTC balance in the
        replay, so it is subtracted here and the position it bought is
        counted at cost until its fill is observed.
        """
        e = self.btc
        for a, q in self.qty.items():
            if q > 0:
                e += value(q, self.latest[a])
        for a, (side, amount, _t) in self.pend.items():
            if side == "buy":
                e -= amount
                e += after_fee(amount)
        return e

    def _sma(self, asset, back=0):
        h = self.hist[asset]
        n = SMA_N
        if len(h) < n + back:
            return None
        seg = h[-n - back: len(h) - back if back else None]
        return sum(seg) // n

    def _buy(self, asset, t, pct):
        e = self.equity()
        spend = (e * pct) // 100
        waiting = sum(a for (s, a, _t) in self.pend.values() if s == "buy")
        avail = self.btc - waiting
        if spend > avail:
            spend = avail
        if spend <= 0:
            return {"action": "hold"}
        pct = (spend * 100) // e
        if pct < 20:
            return {"action": "hold"}
        self.pend[asset] = ("buy", spend, t)
        return {"action": "buy", "pct": pct}

    def _sell(self, asset, t):
        e = self.equity()
        q = self.qty.get(asset, 0)
        if q <= 0:
            return {"action": "hold"}
        want = e  # sell the whole position: want is at least the position
        sell_qty = (want * PBTC) // self.latest[asset]
        if sell_qty <= 0:
            return {"action": "hold"}
        if sell_qty > q:
            sell_qty = q
        pct = (sell_qty * self.latest[asset] * 100) // (e * PBTC)
        if pct < 20:
            pct = 20
        self.pend[asset] = ("sell", sell_qty, t)
        self.cool_until[asset] = t + COOL_BARS * STEP_MS
        return {"action": "sell", "pct": pct}

    def decide(self, line):
        asset = line["asset"]
        t = line["t"]
        try:
            o = int(line["open"])
            c = int(line["close"])
        except (KeyError, ValueError):
            return {"action": "hold"}
        self.lines_seen += 1

        # Eligibility insurance: one 20% buy if nothing has filled yet.
        if (not self.filled_trade and not self.force_outstanding
                and self.lines_seen >= FORCE_LINE
                and self.qty.get(asset, 0) == 0 and asset not in self.pend):
            self._apply_fill(asset, line)
            self.latest[asset] = c
            self.hist.setdefault(asset, []).append(c)
            d = self._buy(asset, t, FORCE_PCT)
            if d["action"] == "buy":
                self.force_outstanding = True
                self.force_asset = asset
            return d

        self._apply_fill(asset, line)
        self.latest[asset] = c
        self.hist.setdefault(asset, []).append(c)

        held = self.qty.get(asset, 0) > 0
        if held:
            sma = self._sma(asset)
            if sma is not None and c * BPS < sma * (BPS - EXIT_BPS):
                return self._sell(asset, t)
            ep = self.entry_price.get(asset)
            if ep is not None and c * BPS < ep * (BPS - STOP_BPS):
                return self._sell(asset, t)
            return {"action": "hold"}

        if t < self.cool_until.get(asset, 0):
            return {"action": "hold"}
        if sum(1 for q in self.qty.values() if q > 0) >= MAX_POS:
            return {"action": "hold"}
        sma = self._sma(asset)
        if sma is None:
            return {"action": "hold"}

        # Entry filters: consecutive closes above the SMA, and the SMA rising.
        # The first candle where the SMA exists already counts toward the
        # confirmation: the warmup guard below only blocks the buy itself,
        # it must not discard that candle's vote (it used to, which delayed
        # the first entry by one bar).
        if c * BPS > sma * (BPS + ENTER_BPS):
            self.above_count[asset] = self.above_count.get(asset, 0) + 1
        else:
            self.above_count[asset] = 0
        now = self._sma(asset, 0)
        ago = self._sma(asset, RISE_BARS)
        if now is not None and ago is not None and now <= ago:
            self.above_count[asset] = 0
        if self.above_count.get(asset, 0) < CONFIRM_BARS:
            return {"action": "hold"}
        if len(self.hist[asset]) < SMA_N + 1:
            return {"action": "hold"}
        return self._buy(asset, t, BUY_PCT)


def main():
    bot = LedgerBot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        try:
            parsed = json.loads(line)
            if not isinstance(parsed, dict):
                raise ValueError("not an object")
            if not isinstance(parsed.get("asset"), str) or type(parsed.get("t")) is not int:
                raise ValueError("bad line")
        except (ValueError, RecursionError):
            parsed = None
        if parsed is None:
            decision = {"action": "hold"}
        else:
            decision = bot.decide(parsed)
        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


main()
