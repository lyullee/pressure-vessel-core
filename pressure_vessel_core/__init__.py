"""Selected calculation and evidence checks for ASME VIII-1 (2017)."""

from . import appendix1, impact_tests, pressure_tests, ug16, ug23, ug27, ug27_shell, ug28, ug32, ug37, ug40
from ._contract import json_data

__all__ = ["SUPPORTED_SELECTORS", "dispatch"]

_RULES = {
    "ug99.pressure": (pressure_tests.hydrostatic_pressure, ["UG-99(b) through (d)", "Endnote 36"], [149, 770]),
    "ug99.combination": (pressure_tests.combination, ["UG-99(e)"], [149]),
    "ug99.vacuum": (pressure_tests.vacuum, ["UG-99(f)"], [149]),
    "ug99.conditions": (pressure_tests.hydrostatic_conditions, ["UG-99(a) and (g) through (k)"], [149, 150]),
    "ug100.pressure": (pressure_tests.pneumatic_pressure, ["UG-100(b)"], [150]),
    "ug100.conditions": (pressure_tests.pneumatic_conditions, ["UG-100(a) and (c) through (e)"], [150, 151]),
    "ug100.combined": (pressure_tests.pneumatic_combined, ["UG-100(b) and (c)", "Endnote 37"], [150, 771]),
    "ug102.gage": (pressure_tests.gage, ["UG-102"], [156]),
    "ug84.acceptance": (impact_tests.acceptance, ["UG-84(c)(2) and (6)", "Figures UG-84.1 and UG-84.1M"], [139, 140, 141, 142]),
    "ug40.limits": (ug40.limits, ["UG-40(a) through (c)", "UG-42(c)"], [120, 121, 122, 123]),
    "ug40.credit": (ug40.credit, ["UG-40(d)", "UG-40(e)", "Figure UG-37.1"], [116, 120]),
    "ug37.factor": (ug37.correction_factor, ["UG-37(a)", "UG-37(d)", "Figure UG-37"], [114, 115, 117]),
    "ug37.figure_areas": (ug37.figure_areas, ["Figure UG-37.1", "UG-37(c) through (h)", "UG-40"], [116, 117, 120]),
    "ug37.material_basis": (ug37.material_basis, ["UG-37(a)", "UG-16(e)", "Endnote 29"], [87, 114, 115, 770]),
    "ug37.review": (ug37.opening_review, ["UG-37(b) through (f)", "UG-37(i)"], [115, 116, 117]),
    "ug37.pad": (ug37.pad_review, ["UG-37(g)", "UG-37(h)"], [117]),
    "ug32.head": (ug32.head_pressure, ["UG-32(a) through (i)"], [102, 103, 433, 434, 770]),
    "ug32.detail": (ug32.head_details, ["UG-32(h) through (p)"], [103]),
    "ug32.flat_spot": (ug32.flat_spot, ["UG-32(n)"], [103]),
    "ug28.pressure": (ug28.trial_pressure, ["UG-28(a) through UG-28(e)", "UG-28(g)"], [93, 94, 95, 96]),
    "ug28.length": (ug28.design_length, ["UG-28(b)", "Figure UG-28", "Figure UG-28.1"], [93, 94, 95]),
    "ug28.transition": (ug28.transition_support, ["Figure UG-28.1"], [95]),
    "ug28.use_route": (ug28.use_route, ["UG-28(h)", "UG-28(i)", "UG-28(j)"], [96]),
    "ug28.marking": (ug28.external_marking, ["UG-28(f)", "Endnote 21"], [96, 770]),
    "ug23.tensile": (ug23.tensile_limit, ["UG-23(a)", "UG-23(c)"], [89, 90, 91, 769]),
    "ug23.compression": (ug23.compression_limit, ["UG-23(b)"], [90]),
    "ug23.primary": (ug23.primary_limits, ["UG-23(c)", "UG-23(d)"], [90, 91, 769]),
    "ug23.discontinuity": (ug23.discontinuity_limit, ["UG-23(e)"], [91, 769]),
    "ug16.corroded_dimension": (ug16.corroded_dimension, ["UG-16(e)"], [87]),
    "ug27.shell": (ug27_shell.shell_internal, ["UG-27", "1-2", "1-3"], [92, 93, 433, 770]),
    "ug27.pipe_radius": (ug27_shell.pipe_inside_radius, ["UG-16(e)", "UG-27 Endnote 19"], [87, 92, 770]),
    "ug27.efficiency": (ug27_shell.effective_efficiency, ["UG-27(b)"], [92]),
    "app1.thickness": (appendix1.required_thickness, ["1-1", "1-2", "1-3"], [433]),
    "app1.pressure": (appendix1.pressure_limit, ["1-1", "1-2", "1-3"], [433]),
}

SUPPORTED_SELECTORS = tuple(sorted(set(_RULES) | set(ug27.RULES)))


def dispatch(selector, inputs):
    """Evaluate a supported rule with JSON-compatible inputs."""
    if type(selector) is not str:
        raise TypeError("selector must be a string")
    if type(inputs) is not dict:
        raise TypeError("inputs must be an object")
    if selector not in _RULES:
        if selector in ug27.RULES:
            return ug27.dispatch(selector, json_data(inputs, allow_tuple=True))
        raise ValueError(f"Unknown selector: {selector}")
    rule, clauses, pages = _RULES[selector]
    arguments = json_data(inputs, allow_tuple=True)
    edition = arguments.pop("edition", "2017")
    if edition != "2017":
        raise ValueError("Only edition 2017 is supported")
    try:
        result = rule(**arguments)
    except OverflowError as exc:
        raise ValueError("Calculation exceeds the supported numeric range") from exc
    return json_data({**result, "selector": selector, "edition": edition,
                      "source": {"clauses": list(clauses), "pdf_pages": list(pages)}})
