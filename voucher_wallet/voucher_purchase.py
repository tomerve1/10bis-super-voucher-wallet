"""Puts a voucher in your 10bis cart and opens checkout. You press the final order button yourself."""
import logging

from playwright.async_api import Error as PlaywrightError, Page, TimeoutError as PlaywrightTimeoutError

import settings
from .exceptions import NotLoggedInError, PurchaseError

log = logging.getLogger("tenbis")


def _test_id(value: str) -> str:
    return f"[data-test-id='{value}']"


async def _open(page: Page, url: str) -> None:
    await page.goto(url, wait_until="domcontentloaded")
    try:
        # Gives the cart time to load. Logged in, the site may never go fully quiet, so don't insist.
        await page.wait_for_load_state("networkidle", timeout=6000)
    except PlaywrightTimeoutError:
        pass


async def prepare_purchase(page: Page, res_id: int, dish_id: int) -> str:
    """Returns the message to show you."""

    page.set_default_timeout(settings.STEP_TIMEOUT_MS)
    await page.bring_to_front()
    add_button = page.locator(_test_id("submitDishBtn"))
    cart = page.locator("div[data-test-id^=shoppingCartDish-]")  # one per item; a button reuses the id
    our_voucher = page.locator(_test_id(f"shoppingcart_image_{dish_id}"))
    address = page.locator(_test_id("address-dropdown"))
    no_address = "10bis asks for an address. Choose one in the 10bis window and try again."
    try:
        await _open(page, settings.STORE_URL.format(res_id=res_id))
        await page.locator(_test_id("restaurantBodyDishList")).wait_for()
        in_cart = await cart.count()
        # 10bis sells one voucher per order, and whatever is already in your cart is never removed.
        if in_cart and not (in_cart == 1 and await our_voucher.count()):
            raise PurchaseError("Your 10bis cart already has something else. Remove it in the 10bis window and try again.")
        if not in_cart:
            await _open(page, settings.DISH_URL.format(res_id=res_id, dish_id=dish_id))
            await add_button.or_(address).first.wait_for()
            if await add_button.is_visible():
                await add_button.click()
                await our_voucher.or_(address).first.wait_for()  # the prompt can appear only after "add"
            if await address.is_visible():
                raise PurchaseError(no_address)
    except PlaywrightError as exc:
        log.info("Purchase step failed: %s", exc)
        raise PurchaseError("Could not add the voucher to the cart. Finish by hand in the 10bis window.") from exc

    checkout = page.locator(_test_id("proceedToCheckoutBtn"))
    login = page.locator(_test_id("login-submit"))
    try:
        await checkout.click()
        # Logged in, checkout is a pop-up over the store page; a guest gets the login form instead.
        await page.locator(_test_id("checkoutSubmitOrderBtn")).or_(login).first.wait_for()
    except PlaywrightError as exc:
        log.info("Checkout did not open: %s", exc)
        return "The voucher is in your cart. Press the checkout button in the 10bis window to finish."
    if await login.count():
        raise NotLoggedInError("Log in to 10bis in the window that opened, then press Prepare order again.")
    return ("Checkout is open in the 10bis window. Check that it charges only your 10bis balance, "
            "not a credit card, then press the order button there.")
