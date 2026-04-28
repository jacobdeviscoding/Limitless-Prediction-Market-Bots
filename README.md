# Limitless Prediction Market Bots

> 🌙 The fastest way to start coding for **Limitless Exchange** — the prediction market on Base.

This repo is an open onboarding kit for anyone who wants to build trading bots, arbitrage scanners, or wallet trackers on Limitless. It ships two ready-to-run tools so you can see live data flowing through your terminal in under five minutes — no API key needed.

Built by **Moon Dev** / Dr. Data Dawg, public for the trading community. Use it, fork it, ship something.

---

## ⚡ What you get out of the box

Two production-style scripts that work right now with **zero credentials** (read-only public endpoints):

### 🐋 `examples/whale_scanner.py` — Whale Watcher
Live feed of every trade ≥ $100 across the most active markets on Limitless.
Shows market title, side, USD size, wallet, and a clickable profile link.

### 📊 `examples/live_eth_15min.py` — Limitless × Polymarket Arb Scanner
Side-by-side bid/ask for the current ETH 15-min market on **both** Limitless and Polymarket, with live arbitrage edge readouts. Both venues resolve against the same Chainlink ETH/USD stream — pure cross-venue arb when prices diverge.

### 🗂️ `examples/fetch_history.py` — Historical Price Fetcher
Pull lifetime price history for any Limitless market into a tidy CSV.

Skip ahead to [Quick Start](#quick-start) to run them, or read on for the Limitless onboarding.

---

## 🆕 What is Limitless?

Limitless is a **binary prediction market on Base** (Coinbase L2). You trade YES/NO shares on future events, fully collateralized in USDC.

### Explain it like I'm 5

- Every market asks a yes/no question — e.g. *"Will BTC close above $100k by Friday?"*
- Each share is priced between **$0.01 and $0.99 USDC**
- One YES share + one NO share = exactly $1.00 of collateral
- The winning side pays **$1.00 per share** at resolution
- You can buy, sell, or post liquidity — same playbook as Polymarket

### What you can trade

- **Crypto** — hourly, 15-min, and daily nonstop markets on BTC, ETH, SOL, AVAX, BNB, DOGE, XRP, etc.
- **Stocks** — pre-market and intraday strike markets (NVDA, KOSPI, Samsung, etc.)
- **Sports, geopolitics, news, AI, pop culture** — growing categories
- **Multi-outcome (NegRisk) markets** — only one option can win, with share conversion built in

### How it's different from Polymarket

| Feature | Polymarket | Limitless |
|---|---|---|
| **Chain** | Polygon | **Base** |
| **Crypto cadence** | Daily / weekly | **Hourly + daily, nonstop** (15-min on majors) |
| **Order book** | CLOB | **Both AMM + CLOB** |
| **Order types** | GTC, GTD, FOK | GTC, FAK, FOK |
| **Maker rewards** | LP rewards | Maker rebates (daily USDC) |
| **Auth** | API key + secret + passphrase | `X-API-Key` (or HMAC for partners) |
| **Volume** | Larger | Smaller — wider spreads, more arb |

### Why bots love Limitless

1. **Hourly + 15-min crypto markets, 24/7** — fresh markets open every 15 min on majors. Polymarket doesn't have this cadence.
2. **The "golden window" — xx:57 → xx:03** each hour is when new hourly markets get listed. Snipe-rich territory.
3. **Smaller order books = wider spreads** = more inefficiencies to farm.
4. **Pyth + Chainlink oracle feeds** stream over the WSS for free — even non-traders can tap them.
5. **Maker rebates** paid daily in USDC for posting limit orders.
6. Some markets are **explicitly tagged `isPolyArbitrage: true`** in the API metadata — Limitless itself flags Polymarket-pair markets.

---

## 🚀 Quick Start

```bash
git clone https://github.com/moondevonyt/Limitless-Prediction-Market-Bots.git
cd Limitless-Prediction-Market-Bots
pip install -r requirements.txt

# all three scripts work with NO API keys (read-only public data)
python examples/whale_scanner.py        # 🐋 live whales
python examples/live_eth_15min.py       # 📊 ETH arb scanner
python examples/fetch_history.py        # 🗂️ historical prices
```

Python 3.10+. If you hit `aiohttp.ClientWSTimeout` errors, run `pip install -U "aiohttp>=3.11"`.

---

## 🐋 Tool 1 — Whale Watcher

```bash
python examples/whale_scanner.py
python examples/whale_scanner.py --min-usd 500           # only $500+
python examples/whale_scanner.py --top 250 --poll 30     # watch top 250 every 30s
```

**What it does:** Limitless has ~980 active markets but no global trade feed. The script ranks markets by 24h volume, watches the top N (default 150), polls each market's `/get-feed-events` endpoint, and prints every trade above your threshold in real-time.

**Output per whale:**
```
  🐋 $  7,777.00  BUY  YES   8102.498994 sh @ 00:31:09
     📊 Will Samsung Electronics be above 200,000 KRW on April 30, 15:30 KST?
     🔗 https://limitless.exchange/markets/will-samsung-electronics-be-above-...
     👤 0xe16b…0E65  https://limitless.exchange/profile/0xe16b9beff963...
```

Whale tier emojis scale with size: 🐠 → 🐟 ($250+) → 🐬 ($500+) → 🦈 ($1k+) → 🐋 ($5k+) → 🐋🐋 ($10k+) → 🐋🐋🐋 ($25k+).

**Args:** `--min-usd`, `--top`, `--poll`, `--concurrency`, `--refresh-markets`

**Use it for:** finding the best wallets to copy-trade, spotting unusual activity, building wallet-quality scoring datasets, watching who's hitting the same size across many markets (likely a single bot to fade or follow).

---

## 📊 Tool 2 — Live ETH 15-min Arb Scanner

```bash
python examples/live_eth_15min.py
```

**What it does:** Auto-discovers the active ETH 15-min market on Limitless (`stableSlug = eth-15min-price`, rotates every 15 min), finds the matching `eth-updown-15m-{ts}` on Polymarket, connects to **both** WebSockets, and shows live bid/ask side-by-side with four arb edges:

- BUY YES on Limitless + BUY DOWN on Polymarket (locked $1 if total < $1)
- BUY NO on Limitless + BUY UP on Polymarket
- BUY YES + NO on Limitless (within-venue complement)
- BUY UP + DOWN on Polymarket (within-venue complement)

**Bonus:** the Limitless WSS streams the **live Chainlink ETH/USD price** via `oraclePriceData` — so the script also shows current ETH, the strike, the Δ from strike, and a countdown to expiry. The same oracle feed is what every BTC/ETH oracle-arb bot needs.

**The arb thesis:** both venues resolve against the **same Chainlink data stream** (`https://data.chain.link/streams/eth-usd`), so any spread between their order books is pure mispricing — no resolution risk.

When you watch it, you'll see Polymarket's spreads are typically much tighter (~$0.01) than Limitless's (~$0.10). That gap itself is the recurring inefficiency to farm with FOK orders on both legs.

---

## 🗂️ Bonus Tool — Historical Price Fetcher

```bash
python examples/fetch_history.py                                     # default: presidential market, lifetime
python examples/fetch_history.py --slug <any-slug> --interval 1w     # any market, custom window
```

Pulls historical prices for any Limitless market and saves a wide-format CSV (one column per outcome) to `data/`. Prints the start time, end time, span, and a tail of the last 10 frames.

The `interval` parameter is a **sliding lookback window**, not bucket size:

| interval | bucket | lookback |
|---|---|---|
| `6h` | 5-min | last 6 hr |
| `1d` | 15-min | last 1 day |
| `1w` | 30-min | last 7 days |
| `1m` | 4-hour | last 30 days |
| `all` | 12-hour | full lifetime |

For oracle-referenced markets (BTC/ETH price markets), the separate `/oracle-candles` endpoint supports proper 1m/5m/15m candles with real `from`/`to` timestamps — that's the right endpoint for price-prediction backtesting.

---

## 📚 Limitless API cheat sheet (everything we learned)

The official docs cover the basics, but here's everything that took digging to find:

### Base URLs
- **REST:** `https://api.limitless.exchange`
- **OpenAPI spec:** `https://api.limitless.exchange/api-json`
- **WebSocket:** `https://ws.limitless.exchange` (Socket.IO)
- **MCP server (live docs):** `https://docs.limitless.exchange/mcp`

### Useful public endpoints (no auth)

| Endpoint | What it gives you |
|---|---|
| `GET /markets/active?page=N&limit=25` | Paginated active markets, full metadata. **Limit caps at 25.** |
| `GET /markets/active/slugs` | Just the slugs for all ~980 active markets, single call |
| `GET /markets/{slug}` | Full market detail incl. tokens, prices, volume |
| `GET /markets/{slug}/orderbook` | Best bids/asks (returns YES book; NO is `1 - YES`) |
| `GET /markets/{slug}/historical-price?interval=...` | Sampled midpoint history |
| `GET /markets/{slug}/events?page=1&limit=100` | Raw on-chain trade events |
| `GET /markets/{slug}/get-feed-events` | **Pretty trade feed** with title, USD, wallet, outcome (used by the whale scanner) |
| `GET /markets/{addressOrSlug}/oracle-candles?interval=5m&from=...&to=...` | Real OHLCV candles for oracle markets |
| `GET /markets/categories/count` | Market counts per category |
| `GET /markets/search?q=...` | Search by keyword |

### WebSocket (Socket.IO) — connect like this

```python
import socketio
sio = socketio.AsyncClient()

@sio.on("orderbookUpdate", namespace="/markets")
async def on_book(data): ...

@sio.on("oraclePriceData", namespace="/markets")
async def on_oracle(data): ...   # FREE live Chainlink/Pyth prices

await sio.connect(
    "https://ws.limitless.exchange",
    namespaces=["/markets"],          # IMPORTANT — namespace, not URL path
    transports=["websocket"],
)
await sio.emit(
    "subscribe_market_prices",
    {"marketSlugs": [slug1, slug2]},  # camelCase key required
    namespace="/markets",
)
```

Subscriptions **replace** previous ones — emit all your slugs in one call, and re-emit on reconnect.

### Gotchas the docs don't tell you

1. **`/api-v1`** is the docs UI URL; the actual API root is `/` (not `/api-v1/...`). All paths above are relative to `https://api.limitless.exchange`.
2. **WSS namespace must be `/markets`**. If you connect with `wss://ws.limitless.exchange/markets` as the path, you'll connect but never receive events. Use the host as the URL and pass `/markets` as the namespace.
3. **Subscription payload key is `marketSlugs`** (camelCase). `slugs`, `markets`, or strings get silently ignored.
4. **`historical-price` ignores `from`/`to`** when `interval` is set. Interval is a fixed lookback window, not a bucket size.
5. **Cloudflare 429s** kick in fast on burst traffic. Use a `User-Agent` header and keep concurrency ≤ 10 if you're polling many markets.
6. **`/markets/active` page limit is 25** (not 50 or 100 like most APIs).
7. **Profile URL on the frontend** is `https://limitless.exchange/profile/<lowercase_wallet>`. The `?address=...` query-param form goes to *your own* logged-in profile, not the wallet's.
8. **Authenticated endpoints** use `X-API-Key` header (or HMAC for partners). For order signing, EIP-712 typed data on Base mainnet — see the [TypeScript starter](https://github.com/limitless-labs-group/agents-starter) for reference.

### Order types

- **GTC** (Good-Till-Cancelled) — standard limit order
- **FAK** (Fill-And-Kill) — fill what you can, cancel rest
- **FOK** (Fill-Or-Kill) — fill 100% or reject (use for both legs of an arb)

### Official SDKs

| Language | Repo |
|---|---|
| TypeScript starter (recommended for trading) | github.com/limitless-labs-group/agents-starter |
| Python SDK | github.com/limitless-labs-group/limitless-sdk |
| Go SDK | github.com/limitless-labs-group/limitless-exchange-go-sdk |
| CLI | github.com/limitless-labs-group/limitless-cli |

---

## 🎯 The cross-venue arb playbook

Six concrete angles for trading Limitless against itself or against Polymarket:

| Strategy | Risk | Edge | Built? |
|---|---|---|---|
| **Same-event cross-venue** (Polymarket YES + Limitless NO < $1) | Low | 2–8% per pair | Scanner ✅ |
| **Within-venue YES+NO complement** | Lowest (FOK) | 1–5% per pair | Scanner ✅ |
| **Lag arb dual-venue** | Medium | Continuous | TODO |
| **Pyth/Chainlink oracle vs Limitless market** | Low | 5–20% per market | TODO |
| **Hyperliquid liq → both venues** | Medium | Carry your existing signal | TODO |
| **Maker rebate farming** | Low | Daily USDC drip | TODO |

The four arb edges are already computed live by `live_eth_15min.py`. To turn it from a scanner into an executor, add wallet signing + FOK orders on both legs.

---

## 🛠️ Setup for actual trading

When you're ready to place orders (not just watch):

```bash
cp .env.example .env
# fill in:
#   PRIVATE_KEY=0x...                # dedicated Base wallet, not your main one
#   LIMITLESS_API_KEY=lmts_...       # from limitless.exchange → Profile → API Keys
```

Fund the wallet with **USDC on Base** (collateral) and **~$1–2 ETH on Base** (gas). US users — order placement is blocked for compliance; use a server in a supported region.

For order signing in Python, the [`limitless-sdk`](https://github.com/limitless-labs-group/limitless-sdk) handles EIP-712 typed data, GTC/FAK/FOK orders, and HMAC partner auth. For TypeScript, the [`agents-starter`](https://github.com/limitless-labs-group/agents-starter) is a complete working example.

---

## 🗺️ Roadmap

| Item | State |
|---|---|
| Whale scanner ($100+ trades, all markets) | ✅ `examples/whale_scanner.py` |
| Live ETH 15-min bid/ask viewer (Limitless × Polymarket) | ✅ `examples/live_eth_15min.py` |
| Historical price fetcher | ✅ `examples/fetch_history.py` |
| First market fetch / first order placed (with API key) | ⏳ |
| `arb/complement_arb_bot.py` (within-venue YES+NO < $1) | 🔜 |
| `arb/oracle_sniper.py` (Pyth → Limitless FOK) | 🔜 |
| `arb/cross_venue_executor.py` (Limitless ↔ Polymarket) | 🔜 |
| `market_making/maker_rebate_bot.py` | 🔜 |
| Wallet quality scorer (using whale_scanner output) | 🔜 |
| Port of MACD 5-min bot from Polymarket repo | 🔜 |

---

## 🏠 House rules

These are Moon Dev's principles carried over from the Polymarket repo. Stick to them and your bots won't suck:

- **Real data only.** No fake/synthetic data. If the script can't get real prices, it fails loud.
- **Errors visible.** No try/except spam. Let things break so you see what's wrong.
- **Don't over-engineer.** First version is ugly. Iterate after the data comes in.
- **Test it. Don't research it.** *— Moon Dev*
- **One wallet per strategy.** Multi-account naming convention from the Polymarket repo (`_DEC11`, `_FEB19`, etc.) keeps blast radius small.
- **Every bot logs to its own CSV** in `data/`. Backtest tooling expects this.
- **Filter US-restricted endpoints.** Limitless blocks order placement from US IPs — use a server in a supported region.

---

## 🤝 Contributing

PRs welcome. The two scripts here are intentionally small and self-contained — keep new tools in the same style: one focused script per file, no shared frameworks until there's a third use case.

If you build something useful on top of these, link it. The more public Limitless tooling, the better the markets.

---

Built by **Moon Dev** 🌙
Public, free, open. Go cook.
