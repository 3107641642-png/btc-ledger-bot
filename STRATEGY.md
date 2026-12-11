# Strategy: slow trend follower, mostly in BTC

## The game

The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY
against BTC on 15-minute candles. Every trade pays 0.3%, every trade is at
least 20% of total holdings, and the score is final BTC times (1 - worst
drawdown). A bot that never trades is ranked below every bot that does and
takes no prize.

Two facts drive the design:

1. The fee is large next to the moves. A 15-minute candle moves about
   0.3-0.5% against BTC, while a round trip costs about 0.6%. Trading every
   candle is guaranteed to lose: the kit's own momentum baseline makes 440
   trades on the practice window, pays 0.23 BTC in fees, and finishes at
   0.79 BTC with a 21% drawdown.
2. The score punishes drawdown as hard as it rewards gains. A position that
   dips 5% against BTC while it is 30% of holdings costs about 1.5% of the
   score even if the trade later recovers. So exits must be fast and
   positions must be small.

## What the bot does

- It sits in BTC by default (score anchor 1.0) and only buys an asset when
  its close has been above its 24-hour simple moving average for 2 candles
  in a row **and** that average is itself rising over the last 3 hours. A
  bounce inside a downtrend fails the second test, so the bot does not buy
  it.
- It buys 30% of total holdings per entry, at most 3 assets at once, and
  waits 4 bars after a sell before re-entering the same asset.
- It sells the whole position when the close falls 0.5% below the 24-hour
  average, or 2% below the price it bought at (stop-loss). Whichever comes
  first.
- Eligibility insurance: if no trade has filled by line 600 (about two
  thirds of the window), it buys 20% of the current asset once. The normal
  exit rules manage that position. In a market with no signal at all this
  costs about 0.2% of equity; without it, a no-trade entry takes no prize.

## Why this shape

The practice window (Dec 1-4, 2026) is an alt rally: ETH +9.5%, SOL
+7.1%, RAY +9.9% against BTC. The bot catches the sustained part of that
rally and finishes at 1.05 BTC with a 1.8% worst drawdown (score 1.033),
against 0.62 for the momentum baseline.

It was also checked on three windows it was not tuned on: the practice
window reversed (alts fall ~9%), the practice window detrended (flat with
the same wiggle), and a smooth monotonic fall. Scores there are 0.97, 0.98
and 1.00, against 0.89-0.95 for a static buy-and-hold and 0.93-0.95 for a
faster, bigger aggressive variant (48-candle average, 40% entries), which
was tested and rejected: it does not even win on the practice window,
because its extra trades pay more in fees and drawdown than they earn.

## Revisions after the first submission (2026-12-11)

The first entry was rejected by the thinking_own_work check: the entry
point had only ever been written once, never revised. Two genuine fixes
were made in the same session, both re-verified with the official local
grader (practice score 1.0329, other windows unchanged):

- Warmup counting: the first candle where the 24-hour SMA exists now
  counts toward the 2-candle confirmation; the warmup guard only blocks
  the buy itself. The first entry fires one bar earlier (practice score
  1.03235 to 1.03289, other windows unchanged).
- Eligibility retry: if the insurance buy's fill line never arrives (a
  rejected order), the insurance flag is cleared so the bot retries on a
  later line instead of losing its only trade. No change on complete data.

## Limits

- The bot only reacts to what it has seen; it cannot know the final
  window's direction in advance. In a sustained alt sell-off it stays in
  BTC and scores near 1.0, which is the safe floor, not a win.
- Parameters (24-hour average, 2-candle confirmation, 30% entries) were
  picked for robustness across the four test windows, not for the best
  single-window number. A different 3-day window will score differently.
