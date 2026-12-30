"""Owns the single Playwright browser. You log in by hand (incl. OTP); we only reuse the resulting cookies."""
import asyncio
import json
import logging
from urllib.parse import urljoin, urlparse

from playwright.async_api import BrowserContext, Page, async_playwright

import settings
from .exceptions import NotLoggedInError, TenbisApiError

log = logging.getLogger("tenbis")

MAX_PARALLEL = 8  # concurrent 10bis requests; each card balance takes about a second

_FETCH_JS = """async ([url, headers, payload]) => {
  const init = {credentials: 'include', headers: {'Accept': 'application/json', ...headers}};
  if (payload) {
    init.method = 'POST';
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(payload);
  }
  const r = await fetch(url, init);
  return {status: r.status, url: r.url, body: await r.text()};
}
"""


def _unauthorized(res: dict) -> bool:
    # api.10bis.co.il may answer "200 OK" with {"unauthorized":401} when its login cookie expired.
    return res["status"] == 401 or res["body"].startswith('{"unauthorized"')


class TenbisSession:
    def __init__(self) -> None:
        self._pw = None
        self._ctx: BrowserContext | None = None
        self._page: Page | None = None
        self._page_lock = asyncio.Lock()
        self._slots = asyncio.Semaphore(MAX_PARALLEL)
        self._token_generation = 0
        self._bff_lock = asyncio.Lock()
        self._bff_generation = 0
        self._user_token: str | None = None  # in memory only
        self.visible = False
        self.hide_after_login = False
        self._hide_task: asyncio.Task | None = None
        self._last_fetch = 0.0

    @property
    def window_open(self) -> bool:
        """Whether a 10bis window is on screen for you to log in or buy."""
        return settings.HIDE_BROWSER and self.visible and self._ctx is not None

    async def start(self) -> None:
        first_run = not settings.PROFILE_DIR.exists()  # nobody is logged in yet: open the window right away
        settings.PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        self._pw = await async_playwright().start()
        await self._launch(visible=first_run)

    async def _launch(self, visible: bool = False) -> None:
        """Starts the one 10bis browser. It has a window only while you need to use it yourself."""
        self.visible = visible or not settings.HIDE_BROWSER
        # A visible window is where you type your login/OTP, directly into 10bis and never into this app.
        self._ctx = await self._pw.chromium.launch_persistent_context(
            str(settings.PROFILE_DIR), headless=not self.visible, channel=settings.BROWSER_CHANNEL, locale="he-IL",
            **({"viewport": None} if self.visible else {})
        )
        self._ctx.on("request", self._on_request)
        self._ctx.on("close", self._on_close)
        self._page = self._ctx.pages[0] if self._ctx.pages else await self._ctx.new_page()
        await self._page.goto(settings.SITE_URL, wait_until="domcontentloaded")

    def _on_close(self, context: BrowserContext) -> None:
        # You closed the window; the next request starts the browser again, hidden.
        if context is self._ctx:
            self._ctx = self._page = None

    async def set_visible(self, visible: bool) -> Page:
        """Restarts the browser with or without a window. Your login stays in the saved profile."""
        visible = visible or not settings.HIDE_BROWSER
        async with self._page_lock:
            if self._ctx and self.visible == visible:
                return await self._api_page()
            for _ in range(MAX_PARALLEL):  # let the requests in flight finish first
                await self._slots.acquire()
            try:
                if self._ctx:
                    old, self._ctx, self._page = self._ctx, None, None
                    await old.close()
                await self._launch(visible)
            finally:
                for _ in range(MAX_PARALLEL):
                    self._slots.release()
            return self._page

    async def show_window(self, hide_after_login: bool) -> Page:
        if self._hide_task:
            self._hide_task.cancel()
        page = await self.set_visible(True)
        self.hide_after_login = hide_after_login
        await page.bring_to_front()
        return page

    def login_succeeded(self) -> None:
        """Hides the window once 10bis answers after you logged in."""
        if self.hide_after_login:
            self.hide_after_login = False
            self._hide_task = asyncio.create_task(self._hide_when_idle())

    async def _hide_when_idle(self) -> None:
        # Restarting the browser takes several seconds, so let the loading after your login finish first.
        clock = asyncio.get_running_loop().time
        while clock() - self._last_fetch < 4:
            await asyncio.sleep(1)
        await self.set_visible(False)

    async def stop(self) -> None:
        if self._ctx:
            await self._ctx.close()
        if self._pw:
            await self._pw.stop()

    @property
    def context(self) -> BrowserContext:
        if not self._ctx:
            raise TenbisApiError("Browser is not running")
        return self._ctx

    async def _api_page(self) -> Page:
        if not self._ctx:
            await self._launch()
        if not self._page or self._page.is_closed():
            self._page = await self.context.new_page()
        # fetch() must run from the 10bis origin so the session cookies are sent.
        if urlparse(self._page.url).netloc != urlparse(settings.SITE_URL).netloc:
            await self._page.goto(settings.SITE_URL, wait_until="domcontentloaded")
        return self._page

    def _on_request(self, request) -> None:
        token = request.headers.get("user-token")
        if token and "10bis" in urlparse(request.url).netloc:
            self._user_token = token

    async def get_json(self, path: str, payload: dict | None = None) -> dict:
        generation = self._token_generation
        try:
            return await self._get_json_once(path, payload)
        except NotLoggedInError:
            # Cookies may still be valid while our in-memory token is missing (app restart) or stale.
            await self._refresh_token(generation)
            return await self._get_json_once(path, payload)

    async def _refresh_token(self, seen_generation: int) -> None:
        """Loads 10bis in a short-lived background tab so the site sends a fresh token.
        The tab you log in on is never reloaded, so typing an OTP is not interrupted."""
        async with self._page_lock:
            if seen_generation != self._token_generation:
                return  # a parallel request already refreshed it
            self._user_token = None
            try:
                page = await self._api_page()
                cdp = await self.context.new_cdp_session(page)
                # context.new_page() would open a visible window and take the focus.
                async with self.context.expect_page(timeout=10_000) as opened:
                    await cdp.send("Target.createTarget",
                                   {"url": "about:blank", "background": True, "newWindow": False})
                tab = await opened.value
                try:
                    await tab.goto(settings.TOKEN_WARMUP_URL, wait_until="networkidle", timeout=20_000)
                finally:
                    await tab.close()
                    await cdp.detach()
            except Exception as exc:
                log.info("Token warm-up failed: %s", exc)
            finally:
                self._token_generation += 1

    async def _fetch(self, url: str, headers: dict, payload: dict | None) -> dict:
        """fetch() inside the 10bis page, so the browser attaches your login cookies."""
        async with self._page_lock:
            page = await self._api_page()
            await self._slots.acquire()  # taken under the lock, so the browser is not restarted under us
        try:
            return await page.evaluate(_FETCH_JS, [url, headers, payload])
        except Exception as exc:  # navigation during evaluate, closed page, ...
            raise TenbisApiError(f"fetch {url} failed: {exc}") from exc
        finally:
            self._last_fetch = asyncio.get_running_loop().time()
            self._slots.release()

    async def _get_json_once(self, path: str, payload: dict | None) -> dict:
        headers = {}
        if self._user_token:
            headers["user-token"] = self._user_token
        res = await self._fetch(urljoin(settings.SITE_URL, path), headers, payload)

        if res["status"] in (401, 403):
            raise NotLoggedInError("10bis rejected the session - log in in the browser window")
        if res["status"] >= 400:
            raise TenbisApiError(f"{path} returned HTTP {res['status']}")
        try:
            data = json.loads(res["body"])
        except json.JSONDecodeError as exc:
            # An HTML body usually means we were redirected to the login page.
            raise NotLoggedInError(f"{path} returned non-JSON (probably not logged in)") from exc
        if isinstance(data, dict) and data.get("Success") is False:
            msg = str(data.get("Errors") or data.get("Message") or "Success=false")
            if any(w in msg.lower() for w in ("auth", "login", "token")):
                raise NotLoggedInError(msg)
            raise TenbisApiError(f"{path}: {msg}")
        return data

    async def get_bff(self, url: str):
        """GET on api.10bis.co.il, signed the way the site does it: login cookie plus two headers."""
        generation = self._bff_generation
        res = await self._fetch(url, settings.BFF_HEADERS, None)
        if _unauthorized(res):  # that login cookie only lives a few minutes
            async with self._bff_lock:
                if generation == self._bff_generation:
                    await self._fetch(settings.ENDPOINTS["refresh_login"], settings.BFF_HEADERS, {})
                    self._bff_generation += 1
            res = await self._fetch(url, settings.BFF_HEADERS, None)
        if _unauthorized(res):
            raise NotLoggedInError("the 10bis login expired")
        if res["status"] != 200:
            raise TenbisApiError(f"HTTP {res['status']} from {urlparse(url).path}")
        try:
            return json.loads(res["body"])
        except json.JSONDecodeError as exc:
            raise TenbisApiError(f"no JSON from {urlparse(url).path}") from exc

    async def open_login(self) -> None:
        await self.show_window(hide_after_login=True)
