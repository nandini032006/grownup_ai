"""Domain exceptions shared by GrowAgain AI modules.

Using specific exception types lets the UI show friendly messages while tests
can assert on exact failure reasons.
"""


class GrowAgainError(Exception):
    """Base class for expected, user-facing errors."""


class ValidationError(GrowAgainError):
    """Input failed validation."""


class NotFoundError(GrowAgainError):
    """A requested record does not exist."""


class PermissionDeniedError(GrowAgainError):
    """The current user is not allowed to perform this action."""


class InvalidStateError(GrowAgainError):
    """The record is not in a state that allows this action."""


class InsufficientCreditsError(GrowAgainError):
    """The user does not have enough Growth Credits for this exchange."""
