"""
🐋 Moon Dev's Limitless Whale Scanner 🐋
========================================
Live feed of every trade ≥ $100 on Limitless Exchange across the most active markets.

Strategy: Limitless has ~980 active markets but no global trade feed. So we
rank markets by 24h volume, watch the top N, and stream trades from each one
via /markets/{slug}/get-feed-events. Whales live where the volume is.

NO API CREDENTIALS NEEDED. Public read-only endpoints.

Run it:
    python examples/whale_scanner.py
    python examples/whale_scanner.py --min-usd 500       # only show $500+
    python examples/whale_scanner.py --top 250 --poll 30 # watch top 250 every 30s

Built by Moon Dev 🌙
"""

import argparse
import asyncio
import time
from collections import deque
from datetime import datetime

import httpx

API = "https://api.limitless.exchange"
MARKET_URL = "https://limitless.exchange/markets/{slug}"
PROFILE_URL = "https://limitless.exchange/profile/{wallet}"
USER_AGENT = "MoonDevWhaleScanner/1.0 (+github.com/moondevonyt)"


# ============================================================
# 🎨 Moon Dev's terminal colors
# ============================================================
class K:
    CY = "\033[96m"; G = "\033[92m"; Y = "\033[93m"; R = "\033[91m"
    M = "\033[35m"; B = "\033[94m"; W = "\033[97m"; DIM = "\033[2m"
    BOLD = "\033[1m"; END = "\033[0m"; O = "\033[38;5;208m"

def c(t, color): return f"{color}{t}{K.END}"


# ============================================================
# 🐋 Whale tier — Moon Dev
# ============================================================
def whale_tier(usd: float) -> tuple[str, str]:
    if usd >= 25_000:  return ("🐋🐋🐋", K.O + K.BOLD)
    if usd >= 10_000:  return ("🐋🐋",   K.O + K.BOLD)
    if usd >= 5_000:   return ("🐋",     K.O)
    if usd >= 1_000:   return ("🦈",     K.M)
    if usd >= 500:     return ("🐬",     K.CY)
    if usd >= 250:     return ("🐟",     K.B)
    return ("🐠", K.W)


# ============================================================
# 🌐 API helpers — Moon Dev
# ============================================================
async def fetch_top_markets_by_volume(client: httpx.AsyncClient, top_n: int) -> list[dict]:
    """Page through active markets, return top N by volume.

    Limitless caps page size at 25, so we walk pages until we have enough
    candidates, then sort by volume desc.
    """
    all_markets = []
    pages_needed = max(1, (top_n + 24) // 25 + 4)  # over-fetch a bit
    for page in range(1, pages_needed + 1):
        r = await client.get(
            f"{API}/markets/active",
            params={"page": page, "limit": 25},
            headers={"User-Agent": USER_AGENT},
            timeout=15,
        )
        r.raise_for_status()
        batch = r.json().get("data", [])
        if not batch:
            break
        all_markets.extend(batch)
        await asyncio.sleep(0.15)  # Moon Dev — be polite to Cloudflare
    all_markets.sort(key=lambda m: -float(m.get("volume", "0") or 0))
    return all_markets[:top_n]


async def fetch_feed_events(client: httpx.AsyncClient, slug: str, limit: int = 10) -> list[dict]:
    """Get the latest feed events for one market. Returns [] on transient errors."""
    try:
        r = await client.get(
            f"{API}/markets/{slug}/get-feed-events",
            params={"page": 1, "limit": limit},
            headers={"User-Agent": USER_AGENT},
            timeout=15,
        )
    except httpx.RequestError:
        return []
    if r.status_code == 429:
        # Moon Dev — Cloudflare rate-limited us, back off
        await asyncio.sleep(2.0)
        return []
    if r.status_code != 200:
        return []
    return r.json().get("events", [])


# ============================================================
# 🖨️  Pretty printer — Moon Dev
# ============================================================
def print_banner(min_usd: float, n_markets: int, total_active: int, poll: int):
    print()
    print(c("  ╔══════════════════════════════════════════════════════════════════════════╗", K.O + K.BOLD))
    print(c("  ║          🐋  MOON DEV'S LIMITLESS WHALE SCANNER  🐋                     ║", K.O + K.BOLD))
    print(c("  ╚══════════════════════════════════════════════════════════════════════════╝", K.O + K.BOLD))
    print()
    print(c(f"  💰 Min size:    ${min_usd:,.0f}", K.G + K.BOLD))
    print(c(f"  📡 Watching:    top {n_markets} of {total_active} active markets (by volume)", K.CY))
    print(c(f"  🔁 Poll cycle:  every {poll}s", K.W))
    print(c(f"  🕒 Started:     {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", K.DIM))
    print(c("  ─────────────────────────────────────────────────────────────────────────────", K.DIM))
    print()


def print_whale(ev: dict):
    data = ev.get("data", {}) or {}
    user = ev.get("user", {}) or {}

    title = data.get("title", "?")
    slug = data.get("slug", "")
    strategy = (data.get("strategy") or "").upper()    # BUY / SELL
    outcome = (data.get("outcome") or "").upper()       # YES / NO
    contracts = data.get("contracts", "?")
    usd = float(data.get("tradeAmountUSD") or 0)
    wallet = user.get("account", "")
    handle = user.get("username") or user.get("displayName") or wallet
    if isinstance(handle, str) and handle.startswith("0x") and len(handle) > 10:
        handle = handle[:6] + "…" + handle[-4:]

    ts = ev.get("timestamp", "")
    try:
        ts_local = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().strftime("%H:%M:%S")
    except Exception:
        ts_local = ts[:19]

    emoji, tier_color = whale_tier(usd)
    side_color = K.G + K.BOLD if strategy == "BUY" else K.R + K.BOLD
    out_color = K.G if outcome == "YES" else K.R

    market_link = MARKET_URL.format(slug=slug)
    # Moon Dev — Limitless lowercases the address in the canonical URL
    profile_link = PROFILE_URL.format(wallet=wallet.lower()) if wallet else ""

    print(
        c(f"  {emoji} ", tier_color) +
        c(f"${usd:>10,.2f}  ", tier_color + K.BOLD) +
        c(f"{strategy:<4}", side_color) +
        c(" ", K.W) +
        c(f"{outcome:<3}", out_color) +
        c(f"  {contracts:>8} sh ", K.DIM) +
        c(f"@ {ts_local}", K.DIM)
    )
    print(c(f"     📊 {title}", K.W + K.BOLD))
    print(c(f"     🔗 {market_link}", K.B))
    if wallet:
        print(c(f"     👤 {handle}  ", K.M) + c(f"{profile_link}", K.DIM))
    print(c("     ────────────────────────────────────────────────────────────────────────", K.DIM))


# ============================================================
# 🚀 Scan loop — Moon Dev
# ============================================================
async def scan_once(client, slugs, seen, sem, min_usd):
    new_whales = []

    async def poll(slug):
        async with sem:
            events = await fetch_feed_events(client, slug)
            for ev in events:
                if ev.get("eventType") != "NEW_TRADE":
                    continue
                tx = ev.get("data", {}).get("txHash")
                if not tx or tx in seen:
                    continue
                seen.add(tx)
                usd = float(ev.get("data", {}).get("tradeAmountUSD") or 0)
                if usd >= min_usd:
                    new_whales.append(ev)

    await asyncio.gather(*(poll(s) for s in slugs))
    new_whales.sort(key=lambda e: e.get("timestamp", ""))
    return new_whales


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-usd", type=float, default=100.0, help="minimum trade size in USD")
    ap.add_argument("--top", type=int, default=150, help="watch top N markets by volume")
    ap.add_argument("--poll", type=int, default=20, help="seconds between scan cycles")
    ap.add_argument("--concurrency", type=int, default=6, help="max concurrent requests")
    ap.add_argument("--refresh-markets", type=int, default=300, help="rerank markets every N seconds")
    args = ap.parse_args()

    seen: set[str] = set()
    seen_order: deque[str] = deque(maxlen=80_000)
    sem = asyncio.Semaphore(args.concurrency)

    timeout = httpx.Timeout(15, connect=5)
    async with httpx.AsyncClient(timeout=timeout) as client:
        # discover total + top markets
        first_r = await client.get(
            f"{API}/markets/active", params={"page": 1, "limit": 1},
            headers={"User-Agent": USER_AGENT}, timeout=10,
        )
        total_active = first_r.json().get("totalMarketsCount", 0)

        markets = await fetch_top_markets_by_volume(client, args.top)
        slugs = [m["slug"] for m in markets]
        last_refresh = time.time()

        print_banner(args.min_usd, len(slugs), total_active, args.poll)

        # warmup — index existing trades so we only print NEW whales going forward
        print(c("  ⏳ Warming up — indexing existing trades to dedupe...", K.Y))
        warmup = await scan_once(client, slugs, set(), sem, min_usd=0)
        for ev in warmup:
            tx = ev.get("data", {}).get("txHash")
            if tx:
                seen.add(tx); seen_order.append(tx)
        # Moon Dev — only preview a trade that ACTUALLY meets the user's threshold
        whales_in_warmup = [
            e for e in warmup
            if float(e.get("data", {}).get("tradeAmountUSD") or 0) >= args.min_usd
        ]
        print(c(f"  ✓ Indexed {len(seen):,} recent trades "
                f"({len(whales_in_warmup)} whales ≥ ${args.min_usd:,.0f})", K.G))
        if whales_in_warmup:
            whales_in_warmup.sort(key=lambda e: -float(e.get("data", {}).get("tradeAmountUSD") or 0))
            print(c("  🐋 Biggest whale in the warmup window:", K.G))
            print()
            print_whale(whales_in_warmup[0])
        print(c("  🟢 Live. Watching for new whales...", K.G + K.BOLD))
        print()

        cycle = 0
        total_whales = 0
        while True:
            cycle += 1
            t0 = time.time()
            whales = await scan_once(client, slugs, seen, sem, args.min_usd)
            for ev in whales:
                print_whale(ev)
                tx = ev.get("data", {}).get("txHash")
                if tx:
                    seen_order.append(tx)
            total_whales += len(whales)

            # bound seen set memory
            if len(seen) > 90_000:
                while len(seen) > 60_000 and seen_order:
                    seen.discard(seen_order.popleft())

            elapsed = time.time() - t0
            if cycle % 10 == 0 or whales:
                print(c(
                    f"  ⏱  cycle {cycle}  ·  {len(whales)} new  ·  "
                    f"total whales {total_whales}  ·  scan {elapsed:.1f}s  ·  "
                    f"watching {len(slugs)} markets",
                    K.DIM,
                ))

            if time.time() - last_refresh > args.refresh_markets:
                markets = await fetch_top_markets_by_volume(client, args.top)
                slugs = [m["slug"] for m in markets]
                last_refresh = time.time()
                print(c(f"  🔄 Reranked top {len(slugs)} markets by volume", K.CY + K.DIM))

            await asyncio.sleep(max(1, args.poll - elapsed))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print(c("\n  🌙 Moon Dev signing off. gn whales.\n", K.CY))
