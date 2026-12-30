"""Local dashboard: python main.py  ->  http://127.0.0.1:8765"""
import asyncio
import base64
import binascii
import logging
import secrets
import socket
import traceback
import webbrowser
from contextlib import asynccontextmanager
from typing import Annotated

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field

import settings
from voucher_wallet import whatsapp_sender
from voucher_wallet.exceptions import NotLoggedInError, PurchaseError, TenbisApiError, WhatsAppError
from voucher_wallet.tenbis_client import TenbisSession
from voucher_wallet.voucher_data import (Ledger, StatusCache, parse_balance, parse_barcode_status, parse_orders,
                                         parse_voucher_card)
from voucher_wallet.voucher_purchase import prepare_purchase

log = logging.getLogger("tenbis")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

session = TenbisSession()
ledger = Ledger()
status_cache = StatusCache()
whatsapp_lock = asyncio.Lock()
whatsapp_qr = ""
open_pages = 0  # dashboard tabs holding /api/alive open (one at a time, see dashboard.html)
# Per-run token: blocks other websites in your browser from POSTing to this local server (CSRF).
LOCAL_TOKEN = secrets.token_urlsafe(32)
# Read once at start, so the page can never be newer than the server that answers it.
DASHBOARD_HTML = (settings.BASE_DIR / "static" / "dashboard.html").read_text(encoding="utf-8")


async def _stop_when_closed(server: uvicorn.Server) -> None:
    """Stops the .exe once its dashboard is closed and no window is waiting for you."""
    clock = asyncio.get_running_loop().time
    seen, last_busy = False, clock()
    while not seen or clock() - last_busy < settings.CLOSE_AFTER_SECONDS:
        await asyncio.sleep(0.2)
        seen = seen or open_pages > 0
        if open_pages or whatsapp_lock.locked() or whatsapp_sender.window_open() or session.window_open:
            last_busy = clock()
    app.state.closed_by_page = server.should_exit = True


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
    await session.start()
    try:
        await _transactions(0)
    except NotLoggedInError:
        log.info("Log in to 10bis in the window that opened.")
        await session.show_window(hide_after_login=True)
    except TenbisApiError as exc:
        log.warning("Could not reach 10bis yet: %s", exc)
    url = f"http://{settings.HOST}:{settings.PORT}"
    log.info("Dashboard: %s", url)
    if settings.OPEN_DASHBOARD:
        # The server starts listening right after this startup step, so open a moment later.
        asyncio.get_running_loop().call_later(1, webbrowser.open, url)
    server = getattr(app.state, "server", None)  # set by the .exe only
    watcher = asyncio.create_task(_stop_when_closed(server)) if server else None
    yield
    if watcher:
        watcher.cancel()
    await session.stop()


app = FastAPI(title="10bis voucher helper", lifespan=lifespan)
# Blocks DNS-rebinding attacks against the local server.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


def require_token(x_local_token: str = Header(default="")) -> None:
    if not secrets.compare_digest(x_local_token, LOCAL_TOKEN):
        raise HTTPException(status_code=403, detail="Missing/invalid local token")


@app.exception_handler(NotLoggedInError)
async def _not_logged_in(_: Request, exc: NotLoggedInError):
    return JSONResponse(status_code=401, content={"error": "not_logged_in", "detail": str(exc)})


@app.exception_handler(PurchaseError)
async def _purchase(_: Request, exc: PurchaseError):
    return JSONResponse(status_code=409, content={"error": "purchase", "detail": str(exc)})


@app.exception_handler(WhatsAppError)
async def _whatsapp(_: Request, exc: WhatsAppError):
    log.warning("WhatsApp: %s", exc)
    return JSONResponse(status_code=409, content={"error": "whatsapp", "detail": str(exc)})


@app.exception_handler(TenbisApiError)
async def _api(_: Request, exc: TenbisApiError):
    log.warning("10bis API error: %s", exc)
    return JSONResponse(status_code=502, content={"error": "tenbis_api", "detail": str(exc)})


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    return DASHBOARD_HTML.replace("__LOCAL_TOKEN__", LOCAL_TOKEN)


@app.get("/api/alive", dependencies=[Depends(require_token)])
async def alive(request: Request):
    """The dashboard keeps this reply open, so the .exe knows when its page is closed."""
    server = getattr(app.state, "server", None)
    if not server:
        return Response(status_code=204)

    async def beat():
        global open_pages
        open_pages += 1
        try:
            # Ends on shutdown too, which would otherwise wait for this reply to finish.
            while not server.should_exit and not await request.is_disconnected():
                yield b"."
                await asyncio.sleep(1)
        finally:
            open_pages -= 1

    return StreamingResponse(beat(), media_type="text/plain")


@app.get("/icon.svg")
async def icon() -> FileResponse:
    return FileResponse(settings.BASE_DIR / "static" / "icon.svg", media_type="image/svg+xml")


async def _store_vouchers(res_id: int) -> dict[int, int]:
    """{amount: dish id} of the vouchers a store sells right now."""
    menu = await session.get_bff(settings.ENDPOINTS["menu"].format(res_id=res_id))
    return {int(dish["price"]): dish["id"] for category in menu.get("categories", []) for dish in category["dishes"]}


@app.get("/api/stores")
async def stores():
    menus = await asyncio.gather(*(_store_vouchers(res_id) for res_id in settings.BUY_STORES))
    return {"stores": [{"id": res_id, "name": settings.STORE_NAMES.get(res_id, str(res_id)), "amounts": sorted(menu)}
                       for res_id, menu in zip(settings.BUY_STORES, menus) if menu]}


@app.post("/api/login", dependencies=[Depends(require_token)])
async def login():
    await session.open_login()
    return {"message": "Log in to 10bis in the window that opened (with the OTP code), then press Refresh. "
                       "The window closes by itself."}


async def _transactions(month_offset: int) -> dict:
    return await session.get_json(settings.ENDPOINTS["transactions"],
                                  {"culture": "he-IL", "uiCulture": "he", "dateBias": month_offset})


async def _balance() -> dict:
    return parse_balance(await _transactions(0))


@app.get("/api/balance")
async def balance():
    result = await _balance()
    session.login_succeeded()
    if not result["found"]:
        result["hint"] = "10bis changed its reply: the balance field was not found (see voucher_wallet/voucher_data.py)"
    return result


@app.get("/api/vouchers")
async def vouchers(months: int = 3, saved: bool = False):
    """saved=true answers quickly with the last known balances; otherwise they are read from 10bis."""
    months = max(1, min(months, 24))
    by_id: dict[str, dict] = {}
    # The current month goes first, so an expired token is refreshed once before the parallel requests.
    payloads = [await _transactions(0)]
    payloads += await asyncio.gather(*(_transactions(offset) for offset in range(-1, -months, -1)))
    for payload in payloads:
        for o in parse_orders(payload):
            if o["is_voucher"]:
                by_id.setdefault(o["id"] or f"{o['date']}|{o['name']}|{o['amount']}", o)
    items = sorted(by_id.values(), key=lambda v: v["date"], reverse=True)
    for item in items:
        item["name"] = settings.STORE_NAMES.get(item["restaurant_id"], item["name"])
    errors = [e for e in await asyncio.gather(*(_attach_direct_status(item, saved) for item in items)) if e]
    warnings = [f"Could not read the balance of {len(errors)} vouchers ({errors[0]})"] if errors else []
    if not saved:
        status_cache.save()
    items = ledger.annotate(items)
    return {"vouchers": items,
            "total_purchased": round(sum(v["amount"] or 0 for v in items), 2),
            "total_remaining": round(sum(max(v["remaining"], 0) for v in items), 2),
            "unverified": sum(v["source"] == "manual" for v in items),
            "warnings": warnings}


async def _attach_direct_status(item: dict, saved: bool) -> str | None:
    """Adds 10bis's own status to the item. Returns the error text if it could not be read."""
    item["source"] = "manual"
    if not item["id"]:
        return None
    status = status_cache.get(item["id"])
    if saved:
        if not status:  # not read yet; the live pass that follows fills it in
            item.update(source="pending", used=0, remaining=0, note="")
    elif not (status and status["fully_used"]):
        try:
            status = await _read_status(item)
        except TenbisApiError as exc:
            log.info("No direct status for order %s: %s", item["id"], exc)
            return str(exc)
        if status:
            status_cache.put(item["id"], status)
    if status:
        item.update(status, source="10bis", note="")
    return None


async def _read_status(item: dict) -> dict | None:
    try:
        card = await session.get_bff(settings.ENDPOINTS["voucher_card"].format(order_id=item["id"]))
        status = parse_voucher_card(card, item["amount"])
        if status:
            return status
        card_error = TenbisApiError("the voucher card has no balance")
    except TenbisApiError as exc:
        card_error = exc
    # Older barcode-type vouchers have no card; their status comes from a different call.
    status = None
    if item["restaurant_id"]:
        path = settings.ENDPOINTS["barcode"].format(order_id=item["id"], res_id=item["restaurant_id"])
        try:
            status = parse_barcode_status(await session.get_json(path))
        except TenbisApiError:
            pass
    if not status:
        raise card_error
    return status


class UsageIn(BaseModel):
    used: float = Field(ge=0)
    note: str = Field(default="", max_length=200)


@app.post("/api/vouchers/{order_id}/usage", dependencies=[Depends(require_token)])
async def set_usage(order_id: str, body: UsageIn):
    return ledger.set_usage(order_id, body.used, body.note)


class PhoneIn(BaseModel):
    images: list[Annotated[str, Field(max_length=1_000_000)]] = Field(min_length=1, max_length=30)  # base64 PNGs


@app.post("/api/whatsapp", dependencies=[Depends(require_token)])
async def send_to_whatsapp(body: PhoneIn):
    try:
        valid = all(base64.b64decode(image, validate=True).startswith(b"\x89PNG") for image in body.images)
    except binascii.Error:
        valid = False
    if not valid:
        raise HTTPException(status_code=422, detail="Invalid picture")
    if whatsapp_lock.locked():
        raise WhatsAppError("Already sending. Finish in the WhatsApp window first")
    async with whatsapp_lock:
        await whatsapp_sender.send_pictures(body.images, _show_qr)
    return {}


def _show_qr(png: bytes) -> None:
    global whatsapp_qr
    whatsapp_qr = f"data:image/png;base64,{base64.b64encode(png).decode()}" if png else ""


@app.get("/api/whatsapp/qr", dependencies=[Depends(require_token)])
async def get_whatsapp_qr():
    """WhatsApp's "link a device" code, while a send is waiting for you to scan it."""
    return {"qr": whatsapp_qr}


class PurchaseIn(BaseModel):
    store: int
    amount: int


@app.post("/api/purchase", dependencies=[Depends(require_token)])
async def purchase(body: PurchaseIn):
    if body.store not in settings.BUY_STORES:
        raise PurchaseError("Unknown store")
    dish_id = (await _store_vouchers(body.store)).get(body.amount)
    if not dish_id:
        raise PurchaseError(f"This store does not sell a ₪{body.amount} voucher")
    balance = (await _balance())["balance"]
    if balance is not None and body.amount > balance:
        raise PurchaseError(f"₪{body.amount} is more than your balance (₪{balance:g})")
    window = await session.show_window(hide_after_login=False)  # you confirm the order there
    return {"message": await prepare_purchase(window, body.store, dish_id)}


def _run_exe() -> None:
    """Double-clicked: don't start twice, and keep the window open if something goes wrong."""
    with socket.socket() as probe:
        if probe.connect_ex((settings.HOST, settings.PORT)) == 0:
            webbrowser.open(f"http://{settings.HOST}:{settings.PORT}")
            return
    print("Voucher Wallet is starting. It stops by itself after you close its web page.")
    app.state.server = uvicorn.Server(uvicorn.Config(app, host=settings.HOST, port=settings.PORT))
    app.state.closed_by_page = False
    try:
        app.state.server.run()
    except KeyboardInterrupt:
        pass
    except BaseException:  # uvicorn exits with SystemExit when startup fails
        traceback.print_exc()
    if not app.state.closed_by_page:
        input("Voucher Wallet stopped. Press Enter to close.")


if __name__ == "__main__":
    if settings.FROZEN:
        _run_exe()
    else:
        uvicorn.run(app, host=settings.HOST, port=settings.PORT)
