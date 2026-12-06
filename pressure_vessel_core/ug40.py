"""Reinforcement limits and credit using supplied dimensions."""

from math import isclose
from .u1 import _flag, _number, _one_of
from .u3 import _text
from .ug23 import _positive


_AREA_TERMS = {"vessel_wall": "A1", "external_nozzle": "A2", "internal_nozzle": "A3",
               "attachment_weld": "A4", "added_reinforcement": "A5"}


_EXCLUDED = ("bolted_flange", "adjacent_tubesheet", "adjacent_flat_head")


_EXCEPTIONS = ("studding_outlet", "forged_straight_hub", "integral_hub")


def limits(*, finished_diameter, vessel_wall, nozzle_inside_radius=None, nozzle_wall=None, reinforcing_height=None,
           inward_nozzle_wall=None, inside_reinforcing_height=None, assumed_opening_under_ug42=False,
           dimension_evidence=None):
    """Return limits from the axis and each wall contour in a qualified opening plane."""
    d = _positive(finished_diameter, "finished opening diameter")
    t = _positive(vessel_wall, "corroded vessel wall")
    assumed = _flag(assumed_opening_under_ug42)
    evidence = _text(dimension_evidence, "corroded dimensions in a normal center plane")
    result = {"status": "HOLD", "parallel_each_side": None, "normal_outside": None, "normal_inside": None,
              "reference": "UG-40(a) through (c)"}
    if None in (d, t, assumed, evidence):
        return result
    if assumed:
        return {**result, "status": "CALCULATED", "parallel_each_side": d, "normal_outside": 2.5 * t,
                "normal_inside": 2.5 * t, "reference": "UG-42(c), UG-40(b)(1), and UG-40(c)(1)"}
    radius = _number(nozzle_inside_radius, "nozzle inside radius")
    tn = _number(nozzle_wall, "effective nozzle wall")
    te = _number(reinforcing_height, "outside height from Figure UG-40")
    ti = _number(inward_nozzle_wall, "effective inward projection wall")
    inner = _number(inside_reinforcing_height, "inside height from Figure UG-40")
    if None in (radius, tn, te):
        return result
    inner_wall = tn if ti is None else ti
    inner_height = te if inner is None else inner
    return {**result, "status": "CALCULATED", "parallel_each_side": max(d, radius + t + tn),
            "normal_outside": min(2.5 * t, 2.5 * tn + te), "normal_inside": min(2.5 * t, 2.5 * inner_wall + inner_height)}


def credit(*, region, claimed_area, parallel_limit=None, normal_limit=None, parallel_extent=None,
           normal_extent=None, area_basis_evidence=None, pressure_excess_evidence=None, exception_evidence=None):
    """Evaluate claimed metal in a pressure-reinforcement plane after allowances."""
    kind = _one_of(region, (*_AREA_TERMS, *_EXCLUDED, *_EXCEPTIONS), "reinforcing region")
    if kind is None:
        raise ValueError("A reinforcing region is required")
    area = _number(claimed_area, "area claimed in the plane")
    out = {"credited_area": None, "area_term": _AREA_TERMS.get(kind), "reference": "UG-40(d) and (e)",
           "opposing_stress_credit": False}
    if kind in _EXCLUDED:
        return {**out, "status": "EXCLUDED", "credited_area": 0.}
    p_lim = _number(parallel_limit, "parallel limit")
    n_lim = _number(normal_limit, "normal limit")
    p = _number(parallel_extent, "furthest extent parallel to wall")
    n = _number(normal_extent, "furthest extent normal to wall")
    evidence = _text(area_basis_evidence, "corroded area and contour measurement evidence")
    if None in (area, p_lim, n_lim, p, n, evidence):
        return {**out, "status": "HOLD"}
    if (p > p_lim and not isclose(p, p_lim, rel_tol=1e-15)) or (n > n_lim and not isclose(n, n_lim, rel_tol=1e-15)):
        return {**out, "status": "CLIP_TO_LIMITS"}
    if kind in ("vessel_wall", "external_nozzle") and _text(pressure_excess_evidence, "excess over pressure wall") is None:
        return {**out, "status": "HOLD"}
    if kind in _EXCEPTIONS and _text(exception_evidence, "code exception evidence") is None:
        return {**out, "status": "HOLD"}
    return {**out, "status": "ELIGIBLE", "credited_area": area}
