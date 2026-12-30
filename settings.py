"""Settings. Nothing personal belongs in this file: it is committed to git."""
import os
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)  # running as VoucherWallet.exe
BASE_DIR = Path(__file__).resolve().parent
# The .exe unpacks itself into a temporary folder, so it keeps its data in your Windows profile.
DATA_DIR = Path(os.environ["LOCALAPPDATA"]) / "VoucherWallet" if FROZEN else BASE_DIR / "data"  # never committed
# The .exe uses the Edge that comes with Windows; "python main.py" uses Playwright's Chromium.
BROWSER_CHANNEL = "msedge" if FROZEN else "chromium"
PROFILE_DIR = DATA_DIR / "browser-profile"       # persistent browser profile (cookies live here)
LEDGER_FILE = DATA_DIR / "voucher_ledger.json"   # your manual "how much did I use" notes
STATUS_CACHE_FILE = DATA_DIR / "used_cards.json"  # last known status of every voucher
WHATSAPP_PROFILE_DIR = DATA_DIR / "whatsapp-profile"  # your WhatsApp Web link, if you use "Send to WhatsApp"
LINK_FILE = DATA_DIR / "dashboard-link.txt"  # the running app's dashboard link, with its key

HOST = "127.0.0.1"   # never bind to 0.0.0.0 - the dashboard can read your voucher codes
PORT = int(os.environ.get("VOUCHER_WALLET_PORT", 8765))
OPEN_DASHBOARD = True  # open the dashboard in your normal browser on start
CLOSE_AFTER_SECONDS = 2  # the .exe stops this long after its last tab is closed; a refresh needs a moment
# Run the 10bis browser without a window, showing it only to log in or buy. Set False to always show it.
HIDE_BROWSER = True

SITE_URL = "https://www.10bis.co.il"

# Internal endpoints of the 10bis website. They are NOT a public API and can change at any time.
ENDPOINTS = {
    # POST; the month is sent in the body as dateBias (0 = current, -1 = previous, ...).
    "transactions": "/NextApi/UserTransactionsReport",
    # GET; per-voucher Used / Amount / ValidDate / BarCodeNumber for a barcode order.
    "barcode": "/NextApi/GetOrderBarcode?culture=he-IL&uiCulture=he&orderId={order_id}&resId={res_id}",
    # GET; balance and card number of one voucher order (Rami Levy, Carrefour, Victory... cards).
    "voucher_card": "https://api.10bis.co.il/api/v2/VoucherCards?orderId={order_id}",
    # POST; renews the short-lived login cookie of api.10bis.co.il.
    "refresh_login": "https://api.10bis.co.il/api/v1/Authentication/RefreshToken",
    # GET; a store's public menu: the voucher amounts it sells.
    "menu": "https://api.10bis.co.il/api/v1/Restaurants/{res_id}/Menu",
}

# Sent with every api.10bis.co.il request, like the website does.
BFF_HEADERS = {"x-app-type": "web", "language": "he"}

# English display names by restaurant id; other stores keep the name 10bis sends.
STORE_NAMES = {26698: "Shufersal", 42779: "Carrefour", 42933: "Rami Levy", 42962: "Victory"}

# Page loaded to let the site re-issue its authenticated calls (we reuse their "user-token" header)
# after a restart or token expiry.
TOKEN_WARMUP_URL = SITE_URL + "/"

# Orders whose restaurant/description contains one of these are treated as supermarket vouchers.
VOUCHER_KEYWORDS = ["שופרסל", "שובר", "ויקטורי", "רמי לוי", "יוחננוף", "קרפור", "טיב טעם", "voucher", "supermarket"]

# Stores offered under "Buy a voucher" (restaurant ids). The amounts come from each store's menu.
BUY_STORES = [42933, 42779, 42962, 26698]
# The store page with one voucher's dialog already open.
DISH_URL = SITE_URL + "/next/restaurants/menu/delivery/{res_id}/?dishId={dish_id}"
STORE_URL = SITE_URL + "/next/restaurants/menu/delivery/{res_id}"
STEP_TIMEOUT_MS = 20_000
