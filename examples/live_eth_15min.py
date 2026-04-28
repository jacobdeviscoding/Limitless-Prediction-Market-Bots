"""
Moon Dev's Live ETH 15-min Bid/Ask — Limitless vs Polymarket
============================================================
Streams the current 15-minute ETH market on BOTH venues and shows
live bid/ask side-by-side with an arbitrage edge readout.

NO API CREDENTIALS REQUIRED. This is read-only public market data.

Both venues run a "ETH above $X by 15:45 UTC" 15-minute market that
resolves against the SAME Chainlink ETH/USD data stream — meaning
mispricings between the two are pure arbitrage (no resolution risk).

WSS endpoints used:
- Limitless:  wss://ws.limitless.exchange  (namespace /markets)
- Polymarket: wss://ws-subscriptions-clob.polymarket.com/ws/market

Run it:
    python examples/live_eth_15min.py

Built by Moon Dev 🌙
"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx
import socketio
import websockets
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.layout import Layout
from rich.align import Align

console = Console()

# ============================================================================
# Moon Dev — config
# ============================================================================

LIMITLESS_API = "https://api.limitless.exchange"
LIMITLESS_WSS = "https://ws.limitless.exchange"
POLY_GAMMA = "https://gamma-api.polymarket.com/markets"
POLY_CLOB = "https://clob.polymarket.com/book"
POLY_WSS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"

REFRESH_HZ = 4               # display refresh per second
ROTATE_GRACE_SECS = 5        # how long after market expiry to wait before rediscovering
REDISCOVER_RETRY_SECS = 3    # backoff between rediscovery retries when next market not yet listed


# ============================================================================
# Moon Dev — shared state (one struct per venue)
# ============================================================================

@dataclass
class VenueBook:
    name: str
    yes_bid: float | None = None
    yes_ask: float | None = None
    no_bid: float | None = None
    no_ask: float | None = None
    last_update: float = 0.0
    slug: str | None = None
    yes_token: str | None = None
    no_token: str | None = None


@dataclass
class State:
    limitless: VenueBook = field(default_factory=lambda: VenueBook("LIMITLESS"))
    polymarket: VenueBook = field(default_factory=lambda: VenueBook("POLYMARKET"))
    eth_price: float | None = None        # live Chainlink ETH/USD from Limitless WSS
    strike: float | None = None
    market_end_ts: int | None = None
    title: str = ""
    started_at: float = field(default_factory=time.time)
    events_lim: int = 0
    events_poly: int = 0


state = State()


# ============================================================================
# Moon Dev — Limitless: discover current 15-min ETH market via REST
# ============================================================================

async def fetch_limitless_eth_15min(client: httpx.AsyncClient) -> dict | None:
    """Find the soonest-expiring active ETH 15-min market on Limitless. 🌙 Moon Dev"""
    now_ms = int(time.time() * 1000)
    candidates = []
    for page in range(1, 6):
        r = await client.get(f"{LIMITLESS_API}/markets/active", params={"page": page, "limit": 25})
        r.raise_for_status()
        data = r.json().get("data", [])
        if not data:
            break
        for m in data:
            cats = m.get("categories", [])
            stable = m.get("stableSlug", "")
            if stable == "eth-15min-price" and "15 min" in cats:
                exp = m.get("expirationTimestamp", 0)
                if exp > now_ms:
                    candidates.append(m)
    if not candidates:
        return None
    candidates.sort(key=lambda m: m["expirationTimestamp"])
    return candidates[0]


async def fetch_limitless_orderbook(client: httpx.AsyncClient, slug: str) -> dict:
    r = await client.get(f"{LIMITLESS_API}/markets/{slug}/orderbook")
    r.raise_for_status()
    return r.json()


# ============================================================================
# Moon Dev — Polymarket: discover the matching 15-min ETH market via Gamma
# ============================================================================

async def fetch_polymarket_eth_15min(client: httpx.AsyncClient, market_end_ts: int) -> dict | None:
    """Polymarket uses slug pattern eth-updown-15m-{15min_boundary_ts}."""
    # Polymarket's slug timestamp = market END minus 15 min (i.e. the START)
    boundary_ts = market_end_ts - 900
    slug = f"eth-updown-15m-{boundary_ts}"
    r = await client.get(POLY_GAMMA, params={"slug": slug, "closed": "false"})
    r.raise_for_status()
    arr = r.json()
    return arr[0] if arr else None


async def fetch_polymarket_orderbook(client: httpx.AsyncClient, token_id: str) -> dict:
    r = await client.get(POLY_CLOB, params={"token_id": token_id})
    r.raise_for_status()
    return r.json()


# ============================================================================
# Moon Dev — best bid/ask helpers
# ============================================================================

def _best_lim(book: dict) -> tuple[float | None, float | None]:
    """Limitless orderbook: bids highest-first, asks lowest-first."""
    bids = book.get("bids", [])
    asks = book.get("asks", [])
    bb = float(bids[0]["price"]) if bids else None
    ba = float(asks[0]["price"]) if asks else None
    return bb, ba


def _best_poly(book: dict) -> tuple[float | None, float | None]:
    """Polymarket orderbook: bids worst-first, asks worst-first → best is bids[-1]/asks[-1]."""
    bids = book.get("bids", [])
    asks = book.get("asks", [])
    bb = float(bids[-1]["price"]) if bids else None
    ba = float(asks[-1]["price"]) if asks else None
    return bb, ba


# ============================================================================
# Moon Dev — Limitless WSS (Socket.IO) listener
# ============================================================================

async def limitless_wss_loop(slug: str):
    sio = socketio.AsyncClient(logger=False, engineio_logger=False)

    @sio.on("orderbookUpdate", namespace="/markets")
    async def on_book(payload):
        if payload.get("marketSlug") != slug:
            return
        book = payload.get("orderbook", {})
        # YES book = orderbook['bids']/['asks']  (Limitless returns YES book by default)
        bb, ba = _best_lim(book)
        state.limitless.yes_bid, state.limitless.yes_ask = bb, ba
        # NO is the complement: bid_no = 1 - ask_yes, ask_no = 1 - bid_yes
        if bb is not None:
            state.limitless.no_ask = round(1 - bb, 4)
        if ba is not None:
            state.limitless.no_bid = round(1 - ba, 4)
        state.limitless.last_update = time.time()
        state.events_lim += 1

    @sio.on("oraclePriceData", namespace="/markets")
    async def on_oracle(payload):
        v = payload.get("value")
        if v:
            state.eth_price = float(v)

    @sio.on("system", namespace="/markets")
    async def on_sys(payload):
        pass  # Moon Dev — quiet on system msgs

    await sio.connect(LIMITLESS_WSS, namespaces=["/markets"], transports=["websocket"], wait_timeout=10)
    await sio.emit("subscribe_market_prices", {"marketSlugs": [slug]}, namespace="/markets")
    await sio.wait()


# ============================================================================
# Moon Dev — Polymarket WSS (raw websockets) listener
# ============================================================================

async def polymarket_wss_loop(yes_token: str, no_token: str):
    """🌙 Moon Dev — Polymarket sometimes drops the socket mid-cycle, so reconnect."""
    sub_msg = json.dumps({"assets_ids": [yes_token, no_token], "type": "market"})
    while True:
        try:
            async with websockets.connect(POLY_WSS, ping_interval=30, ping_timeout=10) as ws:
                await ws.send(sub_msg)
                async for raw in ws:
                    try:
                        data = json.loads(raw)
                    except Exception:
                        continue
                    events = data if isinstance(data, list) else [data]
                    for ev in events:
                        if ev.get("event_type") != "book":
                            continue
                        token_id = ev.get("asset_id", "")
                        bb, ba = _best_poly(ev)
                        if token_id == yes_token:
                            state.polymarket.yes_bid, state.polymarket.yes_ask = bb, ba
                        elif token_id == no_token:
                            state.polymarket.no_bid, state.polymarket.no_ask = bb, ba
                        state.polymarket.last_update = time.time()
                        state.events_poly += 1
        except asyncio.CancelledError:
            raise
        except Exception:
            # socket dropped (resolved asset, network blip, etc.) — reconnect on the same tokens
            await asyncio.sleep(2)


# ============================================================================
# Moon Dev — colorful display
# ============================================================================

def _fmt(p):
    if p is None:
        return Text("---", style="dim")
    return Text(f"{p:.3f}", style="bold")


def _spread_pct(bid, ask):
    if bid is None or ask is None or bid == 0:
        return None
    return (ask - bid) / ((ask + bid) / 2) * 100


def _countdown(end_ts):
    if not end_ts:
        return "?:??"
    secs = max(0, end_ts - int(time.time()))
    return f"{secs // 60}m {secs % 60:02d}s"


def render() -> Layout:
    layout = Layout()

    # ---- header ----
    eth = f"${state.eth_price:,.2f}" if state.eth_price else "---"
    strike = f"${state.strike:,.2f}" if state.strike else "---"
    delta = ""
    if state.eth_price and state.strike:
        d = state.eth_price - state.strike
        sign = "+" if d >= 0 else ""
        color = "green" if d >= 0 else "red"
        delta = f"[{color}]{sign}${d:,.2f}[/]"
    header_txt = (
        f"[bold cyan]🌙 Moon Dev's ETH 15-min Bid/Ask — Limitless vs Polymarket[/]\n"
        f"[white]{state.title or 'discovering market...'}[/]\n"
        f"ETH: [yellow]{eth}[/]  Strike: [magenta]{strike}[/]  Δ: {delta}  "
        f"Time left: [bold]{_countdown(state.market_end_ts)}[/]"
    )
    header = Panel(Align.center(header_txt, vertical="middle"), border_style="cyan")

    # ---- bid/ask table ----
    t = Table(show_header=True, header_style="bold white", border_style="bright_blue", expand=True)
    t.add_column("", style="bold", width=12)
    t.add_column("LIMITLESS YES", justify="center")
    t.add_column("LIMITLESS NO", justify="center")
    t.add_column("POLYMARKET UP", justify="center")
    t.add_column("POLYMARKET DOWN", justify="center")

    L = state.limitless
    P = state.polymarket
    t.add_row(
        Text("BID", style="green"),
        _fmt(L.yes_bid), _fmt(L.no_bid), _fmt(P.yes_bid), _fmt(P.no_bid),
    )
    t.add_row(
        Text("ASK", style="red"),
        _fmt(L.yes_ask), _fmt(L.no_ask), _fmt(P.yes_ask), _fmt(P.no_ask),
    )

    def mid(b, a):
        if b is None or a is None: return None
        return (b + a) / 2
    t.add_row(
        Text("MID", style="cyan"),
        _fmt(mid(L.yes_bid, L.yes_ask)),
        _fmt(mid(L.no_bid, L.no_ask)),
        _fmt(mid(P.yes_bid, P.yes_ask)),
        _fmt(mid(P.no_bid, P.no_ask)),
    )

    def sp(b, a):
        s = _spread_pct(b, a)
        return Text(f"{s:.1f}%", style="dim") if s is not None else Text("---", style="dim")
    t.add_row(
        Text("SPREAD", style="dim"),
        sp(L.yes_bid, L.yes_ask), sp(L.no_bid, L.no_ask),
        sp(P.yes_bid, P.yes_ask), sp(P.no_bid, P.no_ask),
    )

    # ---- arb edges ----
    arb_lines = []

    def fmt_edge(label, total):
        if total is None:
            return f"  {label}: [dim]waiting...[/]"
        edge = 1.0 - total
        if total < 0.99:
            return f"  {label}: total=[bold yellow]{total:.4f}[/]  → [bold green]+${edge:.4f} per pair  ✅ ARB[/]"
        return f"  {label}: total=[bold]{total:.4f}[/]  → [dim]{edge:+.4f} no edge[/]"

    # Buy YES on Limitless + buy DOWN on Polymarket = locked $1
    a = L.yes_ask; b = P.no_ask
    total1 = (a + b) if (a is not None and b is not None) else None
    arb_lines.append(fmt_edge("BUY YES_LIM + BUY DOWN_POLY", total1))

    # Buy NO on Limitless + buy UP on Polymarket = locked $1
    a = L.no_ask; b = P.yes_ask
    total2 = (a + b) if (a is not None and b is not None) else None
    arb_lines.append(fmt_edge("BUY NO_LIM  + BUY UP_POLY  ", total2))

    # Within-Limitless YES+NO < $1 (the classic complement arb)
    if L.yes_ask and L.no_ask:
        within = L.yes_ask + L.no_ask
        arb_lines.append(fmt_edge("BUY YES_LIM + BUY NO_LIM   ", within))

    # Within-Polymarket UP+DOWN < $1
    if P.yes_ask and P.no_ask:
        within = P.yes_ask + P.no_ask
        arb_lines.append(fmt_edge("BUY UP_POLY + BUY DOWN_POLY", within))

    arb_panel = Panel("\n".join(arb_lines), title="[bold]💰 Arbitrage Edge[/]", border_style="green")

    # ---- footer ----
    elapsed = int(time.time() - state.started_at)
    footer_txt = (
        f"events: limitless [cyan]{state.events_lim}[/]  polymarket [magenta]{state.events_poly}[/]  "
        f"running [dim]{elapsed//60}m {elapsed%60:02d}s[/]  "
        f"updated [dim]{datetime.now().strftime('%H:%M:%S')}[/]  "
        f"[dim]ctrl+c to exit[/]"
    )
    footer = Panel(Align.center(footer_txt), border_style="dim")

    layout.split_column(
        Layout(header, size=5),
        Layout(t, size=8),
        Layout(arb_panel, size=8),
        Layout(footer, size=3),
    )
    return layout


# ============================================================================
# Moon Dev — discovery + supervisor
# ============================================================================

async def display_loop():
    with Live(render(), refresh_per_second=REFRESH_HZ, console=console, screen=False) as live:
        while True:
            live.update(render())
            await asyncio.sleep(1 / REFRESH_HZ)


async def discover_and_seed(client: httpx.AsyncClient) -> tuple[str | None, str | None, str | None]:
    """🌙 Moon Dev — find current 15-min ETH market on both venues, seed REST books, update state.
    Returns (limitless_slug, poly_yes_token, poly_no_token). Limitless slug is required;
    poly tokens are None when Polymarket has no matching market this cycle."""
    lim_market = await fetch_limitless_eth_15min(client)
    if not lim_market:
        return None, None, None

    slug = lim_market["slug"]
    # reset venue books so a stale book never leaks across rotations
    state.limitless = VenueBook(
        "LIMITLESS",
        slug=slug,
        yes_token=lim_market["tokens"]["yes"],
        no_token=lim_market["tokens"]["no"],
    )
    state.title = lim_market["title"]
    state.market_end_ts = lim_market["expirationTimestamp"] // 1000
    try:
        state.strike = float(lim_market["title"].split("$")[1].split(" ")[0].replace(",", ""))
    except Exception:
        state.strike = None

    # seed limitless book
    lim_book = await fetch_limitless_orderbook(client, slug)
    bb, ba = _best_lim(lim_book)
    state.limitless.yes_bid, state.limitless.yes_ask = bb, ba
    if bb is not None: state.limitless.no_ask = round(1 - bb, 4)
    if ba is not None: state.limitless.no_bid = round(1 - ba, 4)

    # polymarket is optional per cycle
    state.polymarket = VenueBook("POLYMARKET")
    poly_market = await fetch_polymarket_eth_15min(client, state.market_end_ts)
    if not poly_market:
        return slug, None, None

    tokens = json.loads(poly_market["clobTokenIds"]) if isinstance(poly_market["clobTokenIds"], str) else poly_market["clobTokenIds"]
    poly_yes_token, poly_no_token = tokens[0], tokens[1]
    state.polymarket.slug = poly_market["slug"]
    state.polymarket.yes_token = poly_yes_token
    state.polymarket.no_token = poly_no_token

    yes_book = await fetch_polymarket_orderbook(client, poly_yes_token)
    no_book = await fetch_polymarket_orderbook(client, poly_no_token)
    state.polymarket.yes_bid, state.polymarket.yes_ask = _best_poly(yes_book)
    state.polymarket.no_bid, state.polymarket.no_ask = _best_poly(no_book)
    return slug, poly_yes_token, poly_no_token


async def main():
    console.print("[cyan]🌙 Moon Dev — discovering ETH 15-min markets...[/]")

    async with httpx.AsyncClient(timeout=10) as client:
        slug, py_yes, py_no = await discover_and_seed(client)
        if not slug:
            console.print("[red]No active ETH 15-min market on Limitless. Exiting.[/]")
            return

        console.print(f"[green]✓ Limitless:[/] {slug}")
        if py_yes:
            console.print(f"[magenta]✓ Polymarket:[/] {state.polymarket.slug}")
        else:
            console.print(f"[yellow]⚠ No matching Polymarket market for end_ts={state.market_end_ts} — Limitless only[/]")

        display_task = asyncio.create_task(display_loop())

        try:
            while True:
                # spawn WSS listeners for the current cycle
                wss_tasks = [asyncio.create_task(limitless_wss_loop(slug))]
                if py_yes and py_no:
                    wss_tasks.append(asyncio.create_task(polymarket_wss_loop(py_yes, py_no)))

                # ride the current market until ROTATE_GRACE_SECS past expiry
                while True:
                    now = int(time.time())
                    if state.market_end_ts and now >= state.market_end_ts + ROTATE_GRACE_SECS:
                        break
                    await asyncio.sleep(1)

                # tear down old subscriptions before reseeding
                for t in wss_tasks:
                    t.cancel()
                await asyncio.gather(*wss_tasks, return_exceptions=True)

                # rediscover next market — both venues mint the new market right at the boundary
                # but Polymarket can lag a few seconds, so retry a couple times before giving up
                slug = py_yes = py_no = None
                for _ in range(10):
                    slug, py_yes, py_no = await discover_and_seed(client)
                    if slug:
                        break
                    await asyncio.sleep(REDISCOVER_RETRY_SECS)

                if not slug:
                    console.print("[red]🌙 Moon Dev — could not find next 15-min Limitless market. Exiting.[/]")
                    break
        finally:
            display_task.cancel()
            await asyncio.gather(display_task, return_exceptions=True)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        console.print("\n[cyan]🌙 Moon Dev signing off. gn.[/]")
