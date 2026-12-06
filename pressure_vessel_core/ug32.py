"""UG-32 formed heads under concave pressure."""
from math import cos, radians, sqrt

from . import appendix1
from .u1 import _exact, _flag, _number, _one_of
from .u3 import _text
from .ug23 import _positive, _required_units

SHAPES = ("ellipsoidal", "torispherical", "hemispherical", "conical", "toriconical")
TENSILE_THRESHOLD = {"SI": 485, "US": 70000}
ROOM_STRESS_CAP = {"SI": 138, "US": 20000}


def _pressure_shell(pressure, thickness, se, geometry, a, b):
    if pressure is not None:
        denom = a*se+b*pressure
        return None if denom <= 0 else pressure*geometry/denom
    return a*se*thickness/(geometry-b*thickness)


def head_pressure(*, units, shape, allowable_stress, efficiency, design_pressure=None,
                  formed_thickness=None, inside_diameter=None, outside_skirt_diameter=None,
                  inside_depth=None, crown_radius=None, knuckle_radius=None,
                  knuckle_formed_thickness=None, half_apex_degrees=None,
                  specified_minimum_tensile=None, room_temperature_allowable=None,
                  appendix32_selected=False, reinforcement_evidence=None, special_cone_evidence=None,
                  bolting_flange=False):
    """Evaluate a head pressure formula or reverse it for a given formed wall thickness."""
    _required_units(units)
    if _one_of(shape, SHAPES, "formed head shape") is None:
        raise ValueError("A head shape is required")
    s, e = _positive(allowable_stress, "allowable stress"), _positive(efficiency, "joint efficiency")
    if s is None or e is None or e > 1:
        raise ValueError("Positive stress and 0 < efficiency <= 1 are required")
    pressure = _number(design_pressure, "design pressure")
    t_s = _positive(formed_thickness, "minimum specified wall after forming")
    d = _positive(inside_diameter, "inside diameter")
    outside = _positive(outside_skirt_diameter, "outside skirt diameter")
    depth = _positive(inside_depth, "inside head depth")
    l = _positive(crown_radius, "crown radius")
    r = _positive(knuckle_radius, "knuckle radius")
    tk = _positive(knuckle_formed_thickness, "formed knuckle thickness")
    angle = _positive(half_apex_degrees, "half apex angle")
    strength = _positive(specified_minimum_tensile, "specified minimum tensile")
    room = _positive(room_temperature_allowable, "room allowable stress")
    _flag(appendix32_selected)
    _flag(bolting_flange)
    _text(reinforcement_evidence, "reinforcement evidence")
    _text(special_cone_evidence, "large-angle cone evidence")
    if pressure is None and t_s is None:
        raise ValueError("Supply a design pressure or a specified finished thickness")
    pending = ["UG-16", "UG-22", "UG-23/UG-24", "UW-12", "Endnote 22 forming thickness"]
    if bolting_flange:
        pending.append("UG-35.1")
    base = {"formula_status": "HOLD", "engineering_status": "HOLD", "required_thickness": None,
            "pressure_limit": None, "pending": pending, "effective_stress": s,
            "references": ["UG-32", "1-4", "Endnotes 22–23"]}
    if appendix32_selected:
        return {**base, "pending": ["Mandatory Appendix 32"], "reason": "APPENDIX_32"}
    if shape in ("ellipsoidal", "torispherical", "hemispherical"):
        if l is None or outside is None:
            return {**base, "reason": "DISHED_HEAD_GEOMETRY"}
        if l > outside:
            return {**base, "reason": "CROWN_RADIUS_LIMIT"}
    details = {}
    equation = None

    if shape == "ellipsoidal":
        if d is None or depth is None:
            return {**base, "reason": "ELLIPSOID_AXIS_DIMENSIONS"}
        if _exact(depth)*4 != _exact(d):
            return {**base, "reason": "USE_APPENDIX_1_4"}
        equation = "UG-32(c)(1)"
        geometry, a, b = d, 2, -.2
        details["acceptable_approximation"] = {"knuckle_radius": .17*d, "spherical_radius": .9*d}
    elif shape == "torispherical":
        if r is None or strength is None:
            return {**base, "reason": "TORISPHERICAL_GEOMETRY_OR_TENSILE_STRENGTH_REQUIRED"}
        if _exact(r) != _exact(.06)*_exact(l) or l != outside:
            return {**base, "reason": "USE_APPENDIX_1_4"}
        if t_s is not None and _exact(r) < 3*_exact(t_s):
            return {**base, "reason": "KNUCKLE_RADIUS_LIMIT"}
        if strength > TENSILE_THRESHOLD[units]:
            if room is None:
                return {**base, "reason": "HIGH_STRENGTH_TORISPHERICAL_STRESS_BASIS"}
            s = min(s, ROOM_STRESS_CAP[units]*min(1, s/room))
        equation = "UG-32(d)(2)"
        geometry, a, b = .885*l, 1, -.1
    elif shape == "hemispherical":
        equation = "UG-32(e)(3)"
        geometry, a, b = l, 2, -.2
    else:
        if d is None or angle is None or not 0 < angle < 90:
            return {**base, "reason": "VALID_CONE_ANGLE_AND_DIAMETER_REQUIRED"}
        c = cos(radians(angle))
        if shape == "conical" and angle > 30 and not special_cone_evidence:
            return {**base, "reason": "APPENDIX_1_5_G_REVIEW"}
        if not reinforcement_evidence:
            pending.append("1-5(d)/(e) reinforcement")
        equation = "UG-32(f)(4)" if shape == "conical" else "UG-32(g) / 1-4(d)(3)"
        geometry, a, b = d/(2*c), 1, -.6
        if shape == "toriconical":
            if outside is None or r is None or tk is None:
                return {**base, "reason": "TORICONICAL_KNUCKLE_GEOMETRY"}
            if _exact(r) < max(_exact(.06)*_exact(outside), 3*_exact(tk)):
                return {**base, "reason": "KNUCKLE_RADIUS_LIMIT"}
            d_i = d-2*r*(1-c)
            if d_i <= 0:
                raise ValueError("Toriconical tangent diameter must be positive")
            geometry = d_i/(2*c)
            m = (3+sqrt(geometry/r))/4
            details = {"toriconical_inside_diameter": d_i, "knuckle_crown_radius": geometry,
                       "knuckle_shape_factor": m}

    se = s*e
    value = _pressure_shell(pressure, t_s, se, geometry, a, b)
    footnote_route = None
    if shape == "hemispherical":
        reference_t = value if pressure is not None else t_s
        reference_p = pressure if pressure is not None else value
        low_t = reference_t is not None and reference_t <= .356*l
        low_p = reference_p is not None and reference_p <= .665*se
        if low_t != low_p:
            return {**base, "reason": "OVERLAPPING_PUBLISHED_LIMITS"}
        if not low_t:
            kwargs = dict(equation="1-3", radius=l, radius_basis="inside", stress=s, efficiency=e,
                          units=units, geometry="hemispherical_head")
            if pressure is None:
                alternative = appendix1.pressure_limit(**kwargs, thickness=t_s)
                value = alternative["pressure_limit"]
            else:
                alternative = appendix1.required_thickness(**kwargs, pressure=pressure)
                value = alternative["required_thickness"]
            equation = "1-3"
    if value is None:
        return {**base, "reason": "FORMULA_LIMIT"}
    if shape in ("ellipsoidal", "torispherical"):
        if t_s is None or _exact(t_s)/_exact(l) < _exact(.002):
            footnote_route = "1-4(f)"
            pending.append("1-4(f) thin head check")
    if shape == "toriconical":
        knuckle = _pressure_shell(pressure, tk, se, geometry*details["knuckle_shape_factor"], 2, -.2)
        if knuckle is None:
            return {**base, "reason": "KNUCKLE_FORMULA_LIMIT"}
        details.update({"required_knuckle_thickness": knuckle} if pressure is not None else
                       {"knuckle_pressure_limit": knuckle})
        if pressure is None:
            value = min(value, knuckle)
    thickness_review = "NOT_REQUESTED"
    if pressure is not None and t_s is not None:
        knuckle_ok = shape != "toriconical" or tk >= details["required_knuckle_thickness"]
        thickness_review = ("THICKNESS_MEETS_FORMULA" if t_s >= value and knuckle_ok
                            else "STAYED_FLAT_REVIEW")
        if thickness_review == "STAYED_FLAT_REVIEW":
            pending.append("UG-47")
    return {**base, **details, "formula_status": "CALCULATED", "equation": equation,
            "effective_stress": s, "required_thickness": value if pressure is not None else None,
            "pressure_limit": value if pressure is None else None,
            "formed_thickness_status": thickness_review, "thin_head_additional_requirement": footnote_route}


def head_details(*, shape, below_required_thickness=None, bolting_flange=None, has_openings=None,
                 stayed_jacket_covers=None, reversed_skirt=None, ug101_evidence=None, ug101_mawp=None,
                 attachment=None, head_thickness=None, shell_thickness=None,
                 skirt_provided=None, skirt_thickness=None, seamless_shell_required_thickness=None,
                 taper_required=None, uw13_evidence=None, ub_joint_evidence=None,
                 internal_weld_taper=None, circumferential_weld_taper=None):
    if _one_of(shape, SHAPES, "shape") is None:
        raise ValueError("A head shape is required")
    _one_of(attachment, ("butt_weld", "brazed", "other"), "head attachment")
    reverse = _flag(reversed_skirt)
    skirt = _flag(skirt_provided)
    taper = _flag(taper_required)
    h, s, sk, required, proof = (_positive(value, name) for name, value in (
        ("head thickness", head_thickness), ("shell thickness", shell_thickness), ("skirt thickness", skirt_thickness),
        ("seamless shell required thickness", seamless_shell_required_thickness), ("proof pressure rating", ug101_mawp)))
    uw = _text(uw13_evidence, "Figure UW-13.1 evidence")
    ub = _text(ub_joint_evidence, "Part UB evidence")
    ug101 = _text(ug101_evidence, "UG-101 proof evidence")
    refs = ["UG-16", "UG-22"]
    for value, ref in (
            (below_required_thickness, "UG-47"), (bolting_flange, "UG-35.1"), (has_openings, "UG-36 through UG-46"),
            (stayed_jacket_covers, "UG-47(c)"), (reverse, "UG-101"),
            (internal_weld_taper, "UW-9"), (circumferential_weld_taper, "UW-13")):
        if _flag(value):
            refs.append(ref)
    if reverse is True:
        reverse_status = "CITED_PROOF_PRESSURE" if ug101 and proof is not None else "HOLD"
    else:
        reverse_status = "NOT_APPLICABLE" if reverse is False else "HOLD"
    if attachment == "brazed":
        refs.append("Part UB")
        skirt_status = "SATISFIES_INPUT_CHECKS" if ub else "HOLD"
    elif attachment == "butt_weld":
        if h is None or s is None or skirt is None or taper is None:
            skirt_status = "HOLD"
        elif not skirt and h <= s:
            skirt_status = "INTEGRAL_SKIRT_NOT_REQUIRED"
        elif not skirt and taper:
            skirt_status = "DOES_NOT_SATISFY"
        elif skirt and None in (sk, required) or h > s and taper and not uw:
            skirt_status = "HOLD"
        elif skirt and sk < required:
            skirt_status = "DOES_NOT_SATISFY"
        else:
            skirt_status = "SATISFIES_INPUT_CHECKS"
    else:
        skirt_status = "HOLD"
    return {"references": refs, "skirt_status": skirt_status, "reversed_skirt_status": reverse_status,
            "reversed_skirt_mawp": proof if reverse_status == "CITED_PROOF_PRESSURE" else None}


def flat_spot(*, actual_diameter, ug34_allowable_diameter=None, ug34_coefficient=None, figure_basis=None):
    diameter = _positive(actual_diameter, "flat spot diameter")
    limit = _positive(ug34_allowable_diameter, "allowable flat head diameter")
    evidence = _text(figure_basis, "UG-34(c)(2)(1) calculation")
    if None in (diameter, limit, evidence) or ug34_coefficient != .25:
        status = "HOLD"
    else:
        status = "AT_OR_BELOW_LIMIT" if diameter <= limit else "LIMIT_EXCEEDED"
    return {"status": status, "reference": "UG-34(c)(2)(1)", "required_coefficient": .25}
