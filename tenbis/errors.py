class TenbisError(Exception):
    """Base error for the helper."""


class NotLoggedInError(TenbisError):
    """Session cookie missing/expired - log in again in the opened browser window."""


class TenbisApiError(TenbisError):
    """Internal endpoint returned an unexpected status or payload (it may have changed)."""


class PurchaseError(TenbisError):
    """Purchase automation could not complete a step; the 10bis window is left open for manual completion."""


class WhatsAppError(TenbisError):
    """The pictures could not be sent through WhatsApp Web."""
