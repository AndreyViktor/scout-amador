"""The error type for problems the user can fix."""


class ScoutError(Exception):
    """Bad input, missing file or wrong setting. The CLI prints the message without a traceback."""
