"""Sends voucher pictures to your own WhatsApp chat through WhatsApp Web, in a browser profile of its own."""
import time
from collections.abc import Callable
from contextlib import suppress

from playwright.async_api import BrowserContext, Error, Page, Playwright, async_playwright

import settings
from .exceptions import WhatsAppError

URL = "https://web.whatsapp.com/"
LINK_TIMEOUT_MS = 180_000  # time to scan the QR code
STEP_TIMEOUT_MS = 60_000
# WhatsApp has no API for this, so these depend on how its page is built today.
QR_CODE = '[data-ref] canvas, canvas[aria-label^="Scan"]'
CHAT_LIST = "#pane-side"
MESSAGE_BOX = '#main footer div[contenteditable="true"]'
# By icon name: the button's label follows the language of your phone.
SEND_BUTTON = ':is(button, [role="button"]):has(title:text-is("ic-send-filled"))'
# Status icons of the messages in the open chat.
PENDING_ICON = '#main title:text-is("wds-ic-status-pending")'
FAILED_ICON = '#main title:text-is("ic-error")'
UPLOAD_SECONDS = 60
SETTLE_SECONDS = 5  # the status icons take a moment to appear
_open_window: BrowserContext | None = None  # left open because the pictures were not sent

_OWN_NUMBER_JS = """() => (localStorage.getItem("last-wid-md") || localStorage.getItem("last-wid") || "")
  .replace(/"/g, "").split(/[:@]/)[0]"""

_PASTE_JS = """([selector, pictures]) => {
  const data = new DataTransfer();
  pictures.forEach((picture, i) => {
    const bytes = Uint8Array.from(atob(picture), c => c.charCodeAt(0));
    data.items.add(new File([bytes], `voucher-${i + 1}.png`, {type: "image/png"}));
  });
  document.querySelector(selector).dispatchEvent(
    new ClipboardEvent("paste", {clipboardData: data, bubbles: true, cancelable: true}));
}"""


async def _wait_for_login(page: Page, show_qr: Callable[[bytes], None]) -> None:
    """Waits for the chats, passing on the QR code meanwhile, so it can be scanned from the dashboard."""
    deadline = time.monotonic() + LINK_TIMEOUT_MS / 1000
    code = page.locator(QR_CODE).first
    while not await page.locator(CHAT_LIST).count():
        if time.monotonic() > deadline:
            raise WhatsAppError("The QR code was not scanned in time. Try again")
        try:
            # WhatsApp replaces the code every few seconds, so it is read again each time.
            show_qr(await code.screenshot(timeout=1000) if await code.count() else b"")
        except Error:
            if page.is_closed():
                raise
        await page.wait_for_timeout(1000)
    show_qr(b"")


async def _wait_for_upload(page: Page, failed_before: int, pending_before: int) -> bool:
    """True once the new messages have left; False if WhatsApp gave up on them or is still uploading."""
    for second in range(1, UPLOAD_SECONDS + 1):
        await page.wait_for_timeout(1000)
        if await page.locator(FAILED_ICON).count() > failed_before:
            return False
        if second >= SETTLE_SECONDS and await page.locator(PENDING_ICON).count() <= pending_before:
            return True
    return False


async def send_to_self(page: Page, pictures: list[str], show_qr: Callable[[bytes], None]) -> bool:
    """pictures are base64 PNGs. Returns whether they left; raises if it could not get as far as sending."""
    step = "open WhatsApp Web"
    try:
        await page.goto(URL, wait_until="domcontentloaded")
        step = "log in to WhatsApp"
        await _wait_for_login(page, show_qr)
        step = "open your own chat"
        number = await page.evaluate(_OWN_NUMBER_JS)
        if not number.isdigit():
            raise WhatsAppError("Could not find your own number in WhatsApp Web")
        await page.goto(f"{URL}send?phone={number}", wait_until="domcontentloaded")
        await page.wait_for_selector(MESSAGE_BOX, timeout=STEP_TIMEOUT_MS)
        step = "attach the pictures"
        await page.evaluate(_PASTE_JS, [MESSAGE_BOX, pictures])
        send = page.locator(SEND_BUTTON).first
        await send.wait_for(timeout=STEP_TIMEOUT_MS)
        # Earlier messages stay in the chat, so only new status icons count.
        failed_before = await page.locator(FAILED_ICON).count()
        pending_before = await page.locator(PENDING_ICON).count()
        await send.click(timeout=STEP_TIMEOUT_MS)
        step = "send the pictures"
        await send.wait_for(state="hidden", timeout=STEP_TIMEOUT_MS)
        return await _wait_for_upload(page, failed_before, pending_before)
    except Error as exc:
        if page.is_closed():
            raise WhatsAppError("The WhatsApp window was closed before the pictures were sent") from exc
        hint = ". Check your chat before trying again" if step == "send the pictures" else ". Try again"
        raise WhatsAppError(f"Could not {step}{hint}") from exc


def _leave_open(pw: Playwright, context: BrowserContext, page: Page) -> None:
    """Hands the window over to you; everything is cleaned up when you close it."""
    global _open_window
    _open_window = context

    async def closed(_) -> None:
        global _open_window
        _open_window = None
        await pw.stop()

    async def page_closed(_) -> None:
        with suppress(Error):  # the browser is usually closing already
            await context.close()

    context.on("close", closed)
    page.on("close", page_closed)


def window_open() -> bool:
    return _open_window is not None


async def send_pictures(pictures: list[str], show_qr: Callable[[bytes], None]) -> None:
    if _open_window:  # its profile is in use, and closing it could lose pictures still being uploaded
        raise WhatsAppError("A WhatsApp window is still open. Close it, then try again")
    settings.WHATSAPP_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    pw = await async_playwright().start()
    keep_open = False
    try:
        try:
            # WhatsApp Web refuses hidden browsers, so it gets a window; the link is kept in the profile.
            context = await pw.chromium.launch_persistent_context(
                str(settings.WHATSAPP_PROFILE_DIR), headless=False, channel=settings.BROWSER_CHANNEL,
                locale="en-US", viewport=None)
        except Error as exc:
            raise WhatsAppError("Could not open the WhatsApp window. Close any earlier one and try again") from exc
        try:
            page = context.pages[0] if context.pages else await context.new_page()
            if not await send_to_self(page, pictures, show_qr):
                keep_open = True  # you decide what to do with the pictures that did not leave
                _leave_open(pw, context, page)
        except WhatsAppError as exc:
            if page.is_closed():  # you closed it yourself
                raise
            keep_open = True
            _leave_open(pw, context, page)
            raise WhatsAppError(f"{exc}. The WhatsApp window stays open: close it when you are done") from exc
        finally:
            show_qr(b"")
            if not keep_open:
                await context.close()
    finally:
        if not keep_open:
            await pw.stop()
