"""Mandatory Appendix 1, paragraphs 1-1 through 1-3 (2017)."""
from math import expm1, isfinite, log1p, sqrt
from .u1 import _number, _one_of

# In Appendix 1-1 the second coefficient is the outside-radius form.
THIN = {"1-1(a)": (1., .4, .5, .385), "1-1(b)": (2., .8, .356, .665)}
THICK = {"1-2(a)": (.5, .385), "1-2(b)": (.5, 1.25), "1-3": (.356, .665)}


def _positive(value, label):
    value = _number(value, label)
    if value is None or value == 0:
        raise ValueError(f"{label} must be positive")
    return value


def _inputs(equation, radius, radius_basis, stress, efficiency, units, geometry):
    if _one_of(equation, THIN.keys() | THICK.keys(), "equation") is None:
        raise ValueError("An equation is required")
    if _one_of(radius_basis, ("inside", "outside"), "radius basis") is None:
        raise ValueError("A radius basis is required")
    if _one_of(units, ("SI", "US"), "unit system") is None:
        raise ValueError("Use SI or US")
    if equation in THIN and radius_basis != "outside":
        raise ValueError("1-1 requires the outside radius")
    if equation == "1-3":
        if _one_of(geometry, ("spherical_shell", "hemispherical_head"), "geometry") is None:
            raise ValueError("1-3 requires the shell or head geometry")
    elif geometry is not None:
        raise ValueError("geometry is applicable only to the 1-3 selector")
    radius = _positive(radius, "radius")
    stress_efficiency = _positive(stress, "stress") * _positive(efficiency, "efficiency")
    if efficiency > 1 or not isfinite(stress_efficiency) or stress_efficiency <= 0:
        raise ValueError("Require 0 < efficiency <= 1 and finite, positive SE")
    return radius, stress_efficiency


def _thickness_ratio(equation, normalized_pressure, radius_basis):
    if equation in THIN:
        a, b, _, _ = THIN[equation]
        return normalized_pressure / (a + b * normalized_pressure)
    if equation == "1-2(b)":
        z_half = sqrt(1 + normalized_pressure)
        ratio = normalized_pressure / (z_half + 1)
        return ratio if radius_basis == "inside" else ratio / z_half
    x = normalized_pressure / (2 if equation == "1-3" else 1)
    return expm1(x) if radius_basis == "inside" else -expm1(-x)


def _pressure_ratio(equation, thickness_ratio, radius_basis):
    if equation in THIN:
        a, b, _, _ = THIN[equation]
        return a * thickness_ratio / (1 - b * thickness_ratio)
    t_over_r = thickness_ratio if radius_basis == "inside" else thickness_ratio / (1 - thickness_ratio)
    if equation == "1-2(b)":
        return t_over_r * (2 + t_over_r)
    return (2 if equation == "1-3" else 1) * log1p(t_over_r)


def _applicability(equation, thickness_ratio, normalized_pressure, radius_basis):
    t_over_r = thickness_ratio if radius_basis == "inside" else thickness_ratio / (1 - thickness_ratio)
    t_max, p_max = THIN[equation][-2:] if equation in THIN else THICK[equation]
    if equation in THIN:
        return t_over_r <= t_max or normalized_pressure <= p_max
    return t_over_r > t_max or normalized_pressure > p_max


def _out(equation, units, radius_basis, key, value, reason):
    return {"equation": equation, "formula_status": "HOLD" if reason else "CALCULATED",
            "engineering_status": "HOLD", "reason": reason, "radius_basis": radius_basis,
            "units": "MPa-mm" if units == "SI" else "psi-in",
            key: value if reason is None else None}


def required_thickness(*, equation, radius, radius_basis, pressure, stress, efficiency, units,
                       geometry=None):
    """Compute required thickness for a selected valid equation using corroded dimensions."""
    rad, se = _inputs(equation, radius, radius_basis, stress, efficiency, units, geometry)
    p = _number(pressure, "pressure")
    if p is None:
        raise ValueError("Pressure is required")
    x = p / se
    key = "required_thickness"
    try:
        ratio = _thickness_ratio(equation, x, radius_basis)
        result = ratio * rad
    except OverflowError:
        return _out(equation, units, radius_basis, key, None, "NUMERICAL_RANGE")
    if not isfinite(result):
        return _out(equation, units, radius_basis, key, None, "NUMERICAL_RANGE")
    if radius_basis == "outside" and ratio >= 1:
        return _out(equation, units, radius_basis, key, None, "NONPOSITIVE_INSIDE_RADIUS")
    reason = None if _applicability(equation, ratio, x, radius_basis) else "FORMULA_LIMIT"
    return _out(equation, units, radius_basis, key, result, reason)


def pressure_limit(*, equation, radius, radius_basis, thickness, stress, efficiency, units,
                   geometry=None):
    """Compute the pressure-only limit from one expression; this is not vessel MAWP."""
    rad, se = _inputs(equation, radius, radius_basis, stress, efficiency, units, geometry)
    t = _number(thickness, "thickness")
    if t is None:
        raise ValueError("Thickness is required")
    ratio = t / rad
    if radius_basis == "outside" and ratio >= 1:
        raise ValueError("Outside radius must exceed thickness")
    x = _pressure_ratio(equation, ratio, radius_basis)
    result = x * se
    if not isfinite(result):
        return _out(equation, units, radius_basis, "pressure_limit", None, "NUMERICAL_RANGE")
    reason = None if _applicability(equation, ratio, x, radius_basis) else "FORMULA_LIMIT"
    return _out(equation, units, radius_basis, "pressure_limit", result, reason)
