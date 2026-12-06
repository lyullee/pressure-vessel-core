"""Validation for text supplied by the caller."""


def _text(value, field):
    if value is not None and (not isinstance(value, str) or not value.strip()):
        raise ValueError(f"{field} must be nonempty text")
    return value
