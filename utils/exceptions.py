class AutomationError(RuntimeError):
    """Base exception for framework/runtime automation errors."""


class SiteBlockedError(AutomationError):
    """Raised when the target site blocks automation (captcha / verification / bot check)."""


class DriverInitError(AutomationError):
    """Raised when a browser driver can't be created/connected."""


class NavigationError(AutomationError):
    """Raised when a page cannot be opened or stabilized."""


class ElementActionError(AutomationError):
    """Raised when an expected element interaction fails (click/type/etc.)."""

