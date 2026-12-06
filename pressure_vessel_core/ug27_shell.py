"""Combine the two UG-27 cylinder directions or the wholly spherical shell rule."""
from fractions import Fraction
from math import isfinite

from . import appendix1
from .u1 import _exact, _flag, _number, _one_of

DIRECTIONS = {
    "hoop": ("UG-27(c)(1)", 1, "-0.6", "0.5", "0.385", "1-2(a)"),
    "axial": ("UG-27(c)(2)", 2, "0.4", "0.5", "1.25", "1-2(b)"),
    "sphere": ("UG-27(d)", 2, "-0.2", "0.356", "0.665", "1-3"),
}


def effective_efficiency(*, joint_efficiency=None, ligament_applies=None, ligament_efficiency=None):
    def validate(value, name):
        value = _number(value, name)
        if value is not None and not 0 < value <= 1:
            raise ValueError(f"{name} must be greater than zero and at most one")
        return value
    needs_ligament = _flag(ligament_applies)
    joint = validate(joint_efficiency, "joint_efficiency")
    ligament = validate(ligament_efficiency, "ligament_efficiency")
    if joint is None or needs_ligament is None or needs_ligament and ligament is None:
        return {"status": "HOLD", "effective_efficiency": None, "governing": []}
    relevant = {"joint": joint, **({"ligament": ligament} if needs_ligament else {})}
    effective = min(relevant.values())
    return {"status": "CALCULATED", "effective_efficiency": effective,
            "governing": [name for name, value in relevant.items() if value == effective]}


def pipe_inside_radius(*, nominal_outside_radius, nominal_wall, units, internal_corrosion=0,
                       external_corrosion=0):
    """Endnote 19 nominal geometry with explicit UG-16(e) corroded geometry."""
    if _one_of(units, ("SI", "US"), "units") is None:
        raise ValueError("A unit system is required")
    names = ("nominal_outside_radius", "nominal_wall", "internal_corrosion", "external_corrosion")
    dimensions = {k: _number(v, k) for k, v in zip(names, (
        nominal_outside_radius, nominal_wall, internal_corrosion, external_corrosion))}
    if any(v is None for v in dimensions.values()):
        raise ValueError("Missing dimensional data")
    outer, wall, inner_loss, outer_loss = (_exact(value) for value in dimensions.values())
    if not outer > wall > inner_loss + outer_loss:
        raise ValueError("Require positive inside radius and residual wall")
    nominal_inside = outer - wall
    return {"nominal_inside_radius": float(nominal_inside),
            "corroded_inside_radius": float(nominal_inside + inner_loss),
            "residual_wall_before_other_allowances": float(wall - inner_loss - outer_loss),
            "unit": "mm" if units == "SI" else "in"}


def _branch(name, rad, stress, efficiency, pressure, thickness, units, allow_appendix):
    clause, a, coefficient, thickness_bound, pressure_bound, alternate = DIRECTIONS[name]
    b, t_bound, p_bound = (Fraction(s) for s in (coefficient, thickness_bound, pressure_bound))
    thickness_case = pressure is not None
    key = "required_thickness" if thickness_case else "pressure_limit"
    if efficiency is None:
        return {"formula_status": "HOLD", "equation": clause, "reason": "MISSING_EFFICIENCY", key: None}
    se = _exact(stress) * _exact(efficiency)
    r = _exact(rad)
    if thickness_case:
        x = _exact(pressure) / se
        denominator = a + b*x
        ratio = x / denominator if denominator > 0 else None
        value = None if ratio is None else ratio*r
    else:
        ratio = _exact(thickness) / r
        denominator = 1 - b*ratio
        x = a*ratio/denominator if denominator > 0 else None
        value = None if x is None else x*se
    t_inside = ratio is not None and ratio <= t_bound
    p_inside = x is not None and x <= p_bound
    gates = {"thickness_within_general_limit": t_inside, "pressure_within_general_limit": p_inside}
    if t_inside and p_inside and value is not None:
        try:
            numeric = float(value)
        except OverflowError:
            numeric = None
        if numeric is not None and isfinite(numeric):
            return {"formula_status": "CALCULATED", "equation": clause, "reason": None, key: numeric, **gates}
        return {"formula_status": "HOLD", "equation": clause, "reason": "NUMERICAL_RANGE", key: None, **gates}
    if t_inside or p_inside:
        # The rounded UG-27 and Appendix thresholds can give both OR guards true.
        return {"formula_status": "HOLD", "equation": clause, "alternate_equation": alternate,
                "reason": "OVERLAPPING_PUBLISHED_LIMITS", key: None, **gates}
    if not allow_appendix:
        return {"formula_status": "HOLD", "equation": clause, "alternate_equation": alternate,
                "reason": "APPENDIX_1_REQUIRED", key: None, **gates}
    parameters = {"equation": alternate, "radius": rad, "radius_basis": "inside", "stress": stress,
                  "efficiency": efficiency, "units": units}
    if name == "sphere":
        parameters["geometry"] = "spherical_shell"
    if thickness_case:
        result = appendix1.required_thickness(**parameters, pressure=pressure)
    else:
        result = appendix1.pressure_limit(**parameters, thickness=thickness)
    return {**result, **gates}


def shell_internal(*, shape, radius, stress, efficiencies, units, pressure=None, thickness=None,
                   allow_appendix_1=True, appendix_32_selected=False, stayed_jacket=None,
                   thickness_reduction=None, external_load_support_review_needed=None):
    """Evaluate pressure-only thickness or the shell's pressure-only limit for corroded dimensions."""
    if _one_of(shape, ("cylinder", "sphere"), "shape") is None:
        raise ValueError("Geometry is required")
    if _one_of(units, ("SI", "US"), "units") is None:
        raise ValueError("Unit system is required")
    if (pressure is None) == (thickness is None):
        raise ValueError("Supply exactly one of pressure or thickness")
    pressure = _number(pressure, "pressure")
    thickness = _number(thickness, "thickness")
    radius, stress = _number(radius, "radius"), _number(stress, "stress")
    if not radius or not stress:
        raise ValueError("Radius and allowable stress must be positive")
    directions = ("hoop", "axial") if shape == "cylinder" else ("sphere",)
    if not isinstance(efficiencies, dict) or set(efficiencies) - set(directions):
        raise ValueError("Use the applicable effective efficiency fields for the geometry")
    effective = {name: _number(efficiencies.get(name), name) for name in directions}
    if any(value is not None and not 0 < value <= 1 for value in effective.values()):
        raise ValueError("Effective efficiencies must be greater than zero and at most one")
    if _flag(allow_appendix_1) is None or _flag(appendix_32_selected) is None:
        raise ValueError("Appendix selection flags must be explicit")
    key = "required_thickness" if pressure is not None else "pressure_limit"
    result = {"formula_status": "HOLD", "engineering_status": "HOLD", "governing": [],
              "units": "MPa-mm" if units == "SI" else "psi-in", key: None, "branches": {}}
    dependencies = ["UG-16", "UG-21", "UG-22", "UG-23/UG-24", "UG-25", "UW-12/UG-53"]
    for flag, requirement in (
            (external_load_support_review_needed, "UG-27(e) support assessment"),
            (stayed_jacket, "UG-47(c)"),
            (thickness_reduction, "UW-9")):
        if _flag(flag) is not False:
            dependencies.append(requirement)
    if appendix_32_selected:
        return {**result, "pending": ["Mandatory Appendix 32"]}
    results = {name: _branch(name, radius, stress, effective[name], pressure, thickness, units, allow_appendix_1)
               for name in directions}
    result.update(pending=dependencies, branches=results)
    if any(branch["formula_status"] != "CALCULATED" for branch in results.values()):
        return result
    values = {name: branch[key] for name, branch in results.items()}
    controlling = (max if pressure is not None else min)(values.values())
    return {**result, "formula_status": "CALCULATED", key: controlling,
            "governing": [name for name, value in values.items() if value == controlling]}
