"""Dimensions after supplied corrosion losses."""

from .u1 import _exact, _number, _one_of


def _required_positive(value, field):
    value = _number(value, field)
    if not value:
        raise ValueError(f"{field} must be positive")
    return _exact(value)


def corroded_dimension(*, kind, nominal, inner_loss, outer_loss):
    directions = {"inside_diameter": (2, 0), "outside_diameter": (0, -2),
                  "inside_radius": (1, 0), "outside_radius": (0, -1), "wall": (-1, -1)}
    if _one_of(kind, directions, "dimension shape") is None:
        raise ValueError("A dimension kind is required")
    size = _required_positive(nominal, "nominal value")
    inside, outside = _number(inner_loss, "inside loss"), _number(outer_loss, "outside loss")
    if inside is None or outside is None:
        return {"status": "HOLD", "corroded_value": None}
    a, b = directions[kind]
    value = size+a*_exact(inside)+b*_exact(outside)
    if value <= 0:
        raise ValueError("Corroded dimension must remain positive")
    return {"status": "CALCULATED", "corroded_value": float(value)}
