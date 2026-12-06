"""Validate and detach data crossing the public calculation boundary."""

from math import isfinite
from sys import float_info


def json_data(value, *, allow_tuple=False, depth=0):
    kind = type(value)
    if value is None or kind in (str, bool):
        return value
    if kind is int:
        if abs(value) > float_info.max:
            raise ValueError("Numeric value exceeds the supported range")
        return value
    if kind is float:
        if not isfinite(value):
            raise ValueError("Numeric values must be finite")
        return value
    if depth >= 64:
        raise ValueError("Data exceed the supported nesting depth or contain a cycle")
    if kind is dict:
        if any(type(key) is not str for key in value):
            raise TypeError("Object keys must be strings")
        return {key: json_data(item, allow_tuple=allow_tuple, depth=depth + 1) for key, item in value.items()}
    if kind is list or allow_tuple and kind is tuple:
        items = [json_data(item, allow_tuple=allow_tuple, depth=depth + 1) for item in value]
        return tuple(items) if kind is tuple else items
    raise TypeError("Use plain JSON-compatible values")
