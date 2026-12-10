# btc-ledger-bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/3107641642-png/btc-ledger-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/3107641642-png/btc-ledger-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A slow trend-following trading bot for make.fun's "BTC Ledger: Trade 3 Assets, Keep the Most BTC" bounty, $50 in USDC. It starts with 1 BTC of paper money, trades ETH, SOL and RAY against BTC on 15-minute candles, and is scored on the BTC it finishes with times (1 - worst drawdown). See STRATEGY.md for how it decides.

## Run it

```sh
python3 main.py < candles.ndjson > decisions.ndjson
```

The bot reads one JSON candle per line on stdin and writes exactly one JSON decision per line on stdout (`{"action":"hold"}`, `{"action":"buy","pct":N}` or `{"action":"sell","pct":N}`, N a whole number 20 to 100). Standard library only, Python 3.13.

## Grade it

With the competition kit (btc-ledger/v1):

```sh
node cli/makefun.mjs grade-local --kit <kit> --bot . --driver docker
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=&utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
