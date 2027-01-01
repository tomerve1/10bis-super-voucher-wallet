# Voucher Wallet

See how much money is left on the supermarket vouchers you bought with 10bis, show their barcodes at the register,
and buy new ones. It runs on your own Windows PC.

> This is a personal project. It is **not** made by, or affiliated with, 10bis.

**Stores:** Rami Levy, Carrefour, Victory and Shufersal.

## Download

Download [VoucherWallet.exe](https://github.com/tomerve1/10bis-super-voucher-wallet/releases/download/v1.0/VoucherWallet.exe)

(MD5 7a41021d30cf78119ff2c5b85ad09eb1)

For Windows 10 or 11. Nothing else to install.

1. Double-click `VoucherWallet.exe`. If Windows shows "Windows protected your PC", press **More info → Run anyway**.
2. A black window opens and then the dashboard. The first start can take about a minute. The app stops by itself
   a few seconds after you close the dashboard page, once any 10bis or WhatsApp window it opened is closed too.
   Closing the black window also stops it. If your browser puts an unused tab to sleep, the app may stop: just
   double-click `VoucherWallet.exe` again.
3. Log in as described in [Logging in](#logging-in).

Your login and voucher numbers are kept in `%LOCALAPPDATA%\VoucherWallet` on your PC.

## What you get

- Your 10bis monthly balance.
- Every voucher with the money left on it, including partly used ones, and its card number.
- A barcode for each voucher that still has money.
- Saving chosen barcodes to your phone (Android or iPhone).
- Filtering, search and sorting.
- A suggestion of which vouchers to buy with your balance.
- Help buying: the app fills your cart and opens checkout. **You press the order button yourself.**

## Run from source with Python (instead of the download)

You need a Windows PC, a 10bis account and Python 3.10 or newer.

### Install (once)

1. Install [Python](https://www.python.org/downloads/). On the first screen, tick **Add python.exe to PATH**.
2. Get the project: download the ZIP from the project page (the green **Code** button → **Download ZIP**) and unzip
   it (right-click the file → **Extract All**).
3. Open the project folder (the one that contains `main.py`). Click the address bar at the top of the window,
   type `powershell` and press Enter.
4. Run these two commands, one at a time. The second downloads a browser and can take a few minutes.

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
```

### Start (every time)

Open PowerShell in the project folder (step 3 above) and run:

```powershell
python main.py
```

After about 10-20 seconds, **Voucher Wallet** opens in your usual browser. The link it opens carries a new key each
time the app starts. If you need the page again, copy the full `Dashboard:` link from PowerShell (it ends with
`#key=…`). Do not share that link.
Keep PowerShell open while you use it. To stop the app, press `Ctrl+C` there.

## Logging in

The app reads 10bis through a hidden browser, so normally you see no other window.

**The first time**, a 10bis window opens:

1. Press **כניסה** (log in) there and enter the code 10bis sends you.
2. Press **Refresh** in Voucher Wallet.

The 10bis window closes by itself a few seconds after your vouchers load. The first load can take a while,
because nothing is saved yet.

When 10bis ends your session, the left menu shows **Not connected**. Press **Log in** there, wait for the 10bis
window (about 10 seconds), and repeat the two steps.

## Using it

The **Refresh** button and the **period** are at the top of both tabs. The period starts at 3 months. Choose
12 or 24 months to find older vouchers that still have money on them.

Your vouchers appear right away with the balances from last time, then update within a few seconds.
**Wait for "Updating…" to disappear before relying on an amount.**

### Dashboard

- **Balances:** your 10bis monthly balance and the total left in vouchers.
- **Buy a voucher:** see below.
- **Purchased vouchers:** date, store, amount, used, left and card number. Filter by store or status
  (with money left, used up), search by card number, and choose the sort order.

If 10bis gives no balance for a voucher, its row has boxes where you can type how much you used and a note.
Press **Save**.

### Barcodes

One card per voucher.

- Use the buttons to see **All**, **Available**, **Used**, **Bought in last 14 days** or **Unknown status**.
- Filter by store, search by card number, and choose the sort order.
- Press **Show barcode** at the register, and **Hide barcode** when you are done.

The barcode is made by this app from the card number. If the register cannot scan it, give the cashier the number.

### Saving barcodes to your phone

On the **Barcodes** tab, tick **Select** on the vouchers you want (or press **Select all shown**). Each one becomes
a picture with the store, the money left, the card number and the barcode, so it works without internet.

- **Send to WhatsApp (experimental, delivery is not confirmed):** the pictures are sent to your own chat through
  WhatsApp Web. The first time, a QR code
  appears in Voucher Wallet: scan it from your phone with **WhatsApp → Linked devices → Link a device** (not with
  the camera). Later it sends without scanning. A WhatsApp window opens while sending, and closes by itself once the
  pictures have left. If they do not leave, the window stays open without an error message: check it, and close it
  when you are done. Up to 30 vouchers at a time.
- **Save pictures:** saves them to your Downloads folder, to move by cable, e-mail or cloud. Some browsers save
  only 10 at a time, so select 10 or fewer and check the folder.
- **Share…:** opens the Windows share window (shown only if your browser supports it).

Linking gives this app the same access to your WhatsApp as any linked device. It only opens your own chat, but
link it only on a PC that is yours and that you trust. To unlink: on your phone, open **Linked devices**, choose
the device and log out. Automating WhatsApp is not allowed by WhatsApp's terms, so use it at your own risk.

A picture does not update: after you pay with a voucher, the amount on it is old, so delete it and save a new one.
Anyone who has a picture can spend the voucher.

### Buying a voucher

1. Pick a store and an amount, or click one of the suggested amounts.
2. Press **Prepare order**. A 10bis window opens with the voucher in your cart and checkout open.
3. Check the payment: it should use your 10bis balance, **not a credit card**.
4. Press the order button there, then close the window.

10bis sells one voucher per order. Your cart must have nothing else in it, and an address must be chosen on the
10bis site. Amounts above your balance cannot be selected.

## Your privacy

- You type your login on 10bis itself. The app never sees your password.
- The app talks only to 10bis. It does not send your data anywhere else, except the voucher pictures you choose
  to send with **Send to WhatsApp** (to your own chat).
- Your login, voucher card numbers, notes and WhatsApp link are saved on your PC: in `%LOCALAPPDATA%\VoucherWallet`
  for the downloaded program, or in the `data` folder inside the project for the Python version.
  **Never send that folder to anyone:** whoever has it can use your accounts and vouchers.
- While the app runs, only the page it opened can read your vouchers: other users and programs that just visit
  its address get nothing.
- To log out and erase everything, close the app and delete that folder.

## Problems

| Problem | What to do |
|---|---|
| `python` is not recognized | Install Python again and tick **Add python.exe to PATH**. Then open a new PowerShell. |
| The app does not start | Python version: close any other PowerShell window that is already running it. |
| "Not connected" | Press **Log in**, log in in the 10bis window, then press **Refresh**. |
| "This page cannot read your vouchers" | Downloaded program: double-click `VoucherWallet.exe` again. Python version: use the full `Dashboard:` link from PowerShell. |
| Nothing loads, though you are logged in | Python version: in `settings.py`, change `HIDE_BROWSER = True` to `False`, save and restart. |
| No vouchers shown | Choose a longer period, and set the filters back to **All**. |
| "Your balance is below the smallest voucher" | Buying becomes possible when your balance renews. |
| Buying stops | Finish by hand in the 10bis window. If your cart has other items, remove them first. |
| Errors that started suddenly | 10bis may have changed their website. Open an issue on the project page, without card numbers or screenshots that show them. |
| "Send to WhatsApp" does not deliver | Check your own WhatsApp chat before trying again. A company network may block sending files through WhatsApp, and WhatsApp can change their website: use **Save pictures**. |

## Updating

Downloaded program: download the new `VoucherWallet.exe` and replace the old file. Python version: extract the
new ZIP over your old folder. Either way you remain logged in. Then start the app again.

## Please note

10bis has no public API. This app uses the same calls as the 10bis website, with your own login. It can stop
working at any time, and automated use may be against 10bis' Terms of Use. Use it only with your own account and
at your own risk.

## For developers

| Path | What it does |
|---|---|
| [main.py](main.py) | Starts the app: local server and its API |
| [settings.py](settings.py) | Settings: stores, store names, voucher keywords, hidden browser, port |
| [voucher_wallet/tenbis_client.py](voucher_wallet/tenbis_client.py) | Browser session that talks to 10bis |
| [voucher_wallet/voucher_data.py](voucher_wallet/voucher_data.py) | Reads voucher details from 10bis replies and saves them |
| [voucher_wallet/voucher_purchase.py](voucher_wallet/voucher_purchase.py) | Helps buy a voucher |
| [voucher_wallet/whatsapp_sender.py](voucher_wallet/whatsapp_sender.py) | Sends voucher pictures to your WhatsApp chat |
| [voucher_wallet/exceptions.py](voucher_wallet/exceptions.py) | Error types |
| [static/dashboard.html](static/dashboard.html) | The dashboard and barcodes page |
| [build_windows_exe.ps1](build_windows_exe.ps1) | Builds `dist\VoucherWallet.exe` and prints its MD5 for the release |

Restart the app after changing a file.

`.gitignore` is an **allow list**: only the files named there can be committed. Add new files to it, and check
that they hold no card numbers or personal details.
