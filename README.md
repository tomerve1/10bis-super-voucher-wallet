# Voucher Wallet

See the money left on the supermarket vouchers you bought with 10bis, show their barcodes at the register, and buy
new ones. Runs on your own Windows PC.

**Stores:** Rami Levy, Carrefour, Victory and Shufersal.

> A personal project, **not** made by or affiliated with 10bis.

## Get started

1. Download [VoucherWallet.exe](https://github.com/tomerve1/10bis-super-voucher-wallet/releases/download/v1.0/VoucherWallet.exe)
   (Windows 10 or 11, MD5 `7a41021d30cf78119ff2c5b85ad09eb1`).
2. Double-click it. If Windows shows "Windows protected your PC", press **More info → Run anyway**.
   The first start can take about a minute.
3. The first time, a 10bis window opens: press **כניסה**, enter the code 10bis sends you, then press **Refresh**
   in Voucher Wallet.

## What you see

*The pictures show made-up data.*

### Dashboard

Your 10bis balance, the money left in vouchers, suggestions of what to buy, and every voucher you bought.

<img src="docs/dashboard.png" alt="Dashboard with balances, buying and the list of vouchers" width="800">

**Buying:** press **Prepare order**, check that the payment uses your 10bis balance (**not a credit card**), and
press the order button yourself.

### Barcodes

One card per voucher. Press **Show barcode** at the register.

<img src="docs/barcodes.png" alt="Voucher cards, one with its barcode open" width="800">

### On your phone

Tick vouchers, then **Save pictures** or **Send to WhatsApp** (experimental). Each picture works without internet.

<img src="docs/phone-picture.png" alt="Voucher picture with store, amount and barcode" width="300">

## Keep it safe

- You log in on 10bis itself. The app never sees your password.
- Your data stays on your PC, in `%LOCALAPPDATA%\VoucherWallet`. **Never send that folder to anyone.**
- Anyone who has a voucher picture can spend it.
- 10bis has no public API: the app can stop working at any time, and automated use may be against the terms of
  10bis and WhatsApp. Use it with your own account, at your own risk.

## More

The [full guide](README.full.md) covers running from source, WhatsApp linking, troubleshooting, updating and
developer notes.

Licensed under [Apache 2.0](LICENSE).
