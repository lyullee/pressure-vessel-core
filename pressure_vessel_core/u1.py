"""Helpers for typed rule inputs."""

from fractions import Fraction
from math import isfinite


def _flag(value):
    if value is not None and type(value) is not bool:
        raise TypeError("A fact flag must be true, false or null")
    return value


def _all(*values):
    if any(value is False for value in values):
        return False
    return None if any(value is None for value in values) else True


def _either(*values):
    if any(value is True for value in values):
        return True
    return None if any(value is None for value in values) else False


def _negate(value):
    return None if value is None else not value


def _number(value, name, minimum=0):
    if value is None:
        return None
    if type(value) not in {int, float} or (type(value) is float and not isfinite(value)):
        raise ValueError(f"{name} must be a finite number")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} is below {minimum}")
    return value


def _one_of(value, choices, name):
    if value is not None and (not isinstance(value, str) or value not in choices):
        raise ValueError(f"Unknown {name}: {value!r}")
    return value


def _exact(value):
    return Fraction(str(value))
