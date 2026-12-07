# PressureVesselCore

PressureVesselCore is a Python library for selected calculations and evidence
checks against ASME BPVC Section VIII, Division 1 (2017). It exposes 37 rule
selectors through a JSON-compatible API. Each result carries its edition and
clause references so it can be saved alongside the calculation inputs.

- **Package** [pressure-vessel-core on PyPI](https://pypi.org/project/pressure-vessel-core/0.1.0/)
- **Release files** [GitHub v0.1.0](https://github.com/lyullee/pressure-vessel-core/releases/tag/v0.1.0)
- **Versioned source archive** [Zenodo DOI 10.5281/zenodo.24891668](https://doi.org/10.5281/zenodo.24891668)

## Installation

Use Python 3.10 or newer. The library has no third-party runtime dependencies.

```sh
python -m pip install pressure-vessel-core==0.1.0
```

For offline installation, download the v0.1.0 wheel and check its SHA-256
before installing. [Download wheel](https://github.com/lyullee/pressure-vessel-core/releases/download/v0.1.0/pressure_vessel_core-0.1.0-py3-none-any.whl) · [SHA256SUMS](https://github.com/lyullee/pressure-vessel-core/releases/download/v0.1.0/SHA256SUMS)

```sh
python -m pip install --no-index --no-deps pressure_vessel_core-0.1.0-py3-none-any.whl
```

## Quick start

Calculate pressure-only thickness for a fictional cylindrical shell. Supply
pressure and stress in MPa, inside radius in mm, and joint efficiency as a
fraction between 0 and 1, with 1 allowed.

```python
from pressure_vessel_core import dispatch

inputs = {
    "pressure_mpa": 1.0,
    "radius_mm": 500.0,
    "stress_mpa": 120.0,
    "efficiency": 0.9,
}
result = dispatch("ug27.c1", inputs)
assert result["formula_status"] == "CALCULATED"
assert result["engineering_status"] == "HOLD"
print(f'{result["required_thickness_mm"]:.3f} mm')
```

The example prints **4.655 mm**. The formula computed a pressure thickness.
The engineering review still needs the applicable checks in `pending_checks`,
including minimum thickness, other loads, joint efficiency, corrosion and
manufacturing allowances.

## Rule coverage

| Rule group | Supported selectors | Scope |
| --- | --- | --- |
| UG-16 | `ug16.corroded_dimension` | Dimension after specified internal and external corrosion losses |
| UG-23 | `ug23.tensile`, `ug23.compression`, `ug23.primary`, `ug23.discontinuity` | Stress selection or stress-limit checks using caller inputs |
| UG-27 | `ug27.c1`, `ug27.c2`, `ug27.d`, `ug27.shell`, `ug27.pipe_radius`, `ug27.efficiency` | Internal-pressure shell checks, pipe radius and effective efficiency |
| App. 1 | `app1.thickness`, `app1.pressure` | Selected Mandatory Appendix 1 alternatives |
| UG-28 | `ug28.pressure`, `ug28.length`, `ug28.transition`, `ug28.use_route`, `ug28.marking` | Trial external pressure, supported length and related checks |
| UG-32 | `ug32.head`, `ug32.detail`, `ug32.flat_spot` | Selected formed-head calculations and construction details |
| UG-37/40 | `ug37.factor`, `ug37.figure_areas`, `ug37.material_basis`, `ug37.review`, `ug37.pad`, `ug40.limits`, `ug40.credit` | Opening reinforcement calculations and evidence checks |
| UG-84 | `ug84.acceptance` | Three-specimen impact-test and applicable retest checks |
| UG-99 | `ug99.pressure`, `ug99.combination`, `ug99.vacuum`, `ug99.conditions` | Selected hydrostatic, combination-unit and vacuum test checks |
| UG-100/102 | `ug100.pressure`, `ug100.conditions`, `ug100.combined`, `ug102.gage` | Selected pneumatic and combined tests and pressure-gage checks |

## API contract

`dispatch(selector, inputs)` accepts a selector string and a dictionary of
keyword arguments for that rule. The default edition is `"2017"`. The three
formula selectors `ug27.c1`, `ug27.c2` and `ug27.d` use MPa and mm. Other
selectors that ask for a unit system accept their documented `SI` or `US`
inputs. Convert values to the rule's units before calling it.

| Result fields | How to use them |
| --- | --- |
| `selector`, `edition`, `source` | Identify the evaluated rule, edition and clause references. PDF page indices depend on the reference copy. |
| `status`, `formula_status` | Read the rule-specific disposition before using a returned number. |
| `engineering_status`, `pending_checks` | Inspect these fields when present to identify outstanding engineering review. |
| `reason`, `missing`, `issues` | Inspect these fields when present to identify missing evidence or an unmet condition. |

`HOLD` indicates that calculation or review needs more information. An
unknown selector, unsupported edition or invalid value raises `ValueError`.
An incompatible argument type or unexpected argument can raise `TypeError`.
Use the selector registry to find the implementing function and its keyword
arguments. [Selector registry](pressure_vessel_core/__init__.py)

```python
from pressure_vessel_core import SUPPORTED_SELECTORS

ug28 = [selector for selector in SUPPORTED_SELECTORS if selector.startswith("ug28.")]
assert "ug28.pressure" in ug28
print(", ".join(ug28))
```

## Supply external reference data

Use values and evidence from the applicable edition and record their origin,
material identification, units and selection basis. The library consumes
values supplied in the request. [External data and rights](NOTICE.md)

### UG-23 allowable stress

The example interpolates between two **fictional** recorded stresses. Its
table identifier shows the expected input format.

```python
from pressure_vessel_core import dispatch

material = {
    "specification": "Fictional-F1",
    "grade": "F",
    "part": "UCS",
    "bolting": False,
    "unit_system": "SI",
    "data_table": "Section II-D/1A",
    "table_reference": "Synthetic stress example",
    "all_grade_limits_evidence": "Fictional grade selection",
    "values": [{"temperature": 20, "stress": 120}, {"temperature": 80, "stress": 108}],
}
result = dispatch("ug23.tensile", {"units": "SI", "temperature": 50, "material": material})
assert result["allowable_tensile_stress"] == 114
```

### UG-28 external pressure

This trial shows the required inputs using a **fictional** cylindrical shell.
The check first returns `HOLD`. A Figure G reading and matching material
curve allow the calculation to proceed.

```python
from math import isclose
from pressure_vessel_core import dispatch

inputs = {
    "units": "SI",
    "shape": "cylinder",
    "outside_size": 1000,
    "thickness": 10,
    "design_pressure": 0.1,
    "design_temperature": 30,
    "design_length": 1000,
    "max_expected_external_difference": 0.1,
    "joint": "seamless",
    "lap_joint": False,
}
assert dispatch("ug28.pressure", inputs)["reason"] == "EXTERNAL_MATERIAL_DATA_NEEDED"
inputs.update(
    geometry_reading={
        "a": 0.002,
        "diameter_thickness_ratio": 100,
        "chart_length_ratio": 1,
        "reference": "Synthetic Figure G reading",
    },
    material_data_source="chart",
    material_basis={
        "specification": "Fictional-F1",
        "grade": "F",
        "units": "SI",
        "edition": "2017",
        "reference": "Synthetic material curve",
    },
    material_curves=[
        {"temperature": 30, "modulus": 190000, "points": [[0.001, 25], [0.003, 55]]}
    ],
)
result = dispatch("ug28.pressure", inputs)
assert result["status"] == "PRESSURE_CAPACITY_SUFFICIENT"
assert isclose(result["factor_b"], 40)
assert isclose(result["allowable_external_pressure"], 4 * 40 / 300)
```

For a real calculation, supply the applicable material curve and a qualified
geometry reading at the required ratios. Preserve those records with the
calculation. The returned trial capacity is one part of external-pressure
review.

### UG-84 impact-test specimens

Record the individual readings and the applicable acceptance basis. The
example uses **fictional** readings and thresholds in joules.

```python
from pressure_vessel_core import dispatch

inputs = {
    "units": "SI",
    "initial_values": [31, 35, 38],
    "required_average": 30,
    "required_single": 25,
}
assert dispatch("ug84.acceptance", inputs)["status"] == "HOLD"
inputs["criteria_evidence"] = "Synthetic criterion and specimen set"
assert dispatch("ug84.acceptance", inputs)["status"] == "ACCEPTED"
```

## Reproduce and save a calculation

Store the selector, input values, package version and complete result together.
For cases that use external data, retain the exact supplier values and the
evidence behind each reference.

```python
import json
from importlib.metadata import version
from pathlib import Path

from pressure_vessel_core import dispatch

selector = "ug27.c1"
cases = []
for pressure in (0.8, 1.0):
    inputs = {"pressure_mpa": pressure, "radius_mm": 500.0, "stress_mpa": 120.0, "efficiency": 0.9}
    cases.append({"selector": selector, "inputs": inputs, "result": dispatch(selector, inputs)})
record = {"package_version": version("pressure-vessel-core"), "cases": cases}
Path("pressure-run.json").write_text(json.dumps(record, indent=2, allow_nan=False), encoding="utf-8")
```

## Verification and engineering scope

The v0.1.0 wheel and source distribution on PyPI match the reviewed GitHub
release artifacts. Isolated installs on Python 3.12 and 3.14 passed the seven
public tests and the original release examples. Zenodo archives the reviewed
source ZIP for this version. [Download source ZIP](https://github.com/lyullee/pressure-vessel-core/releases/download/v0.1.0/pressure-vessel-core-public-0.1.0.zip) · [v0.1.0 verification receipt](https://github.com/lyullee/pressure-vessel-core/releases/download/v0.1.0/verification_receipt.json)

The library evaluates individual rules. Review the full set of applicable
design, fabrication and inspection requirements separately before using the
results in engineering decisions. Direct comparison against the applicable
2017 Section II Part D external-pressure figures and specimen-level 2017
UG-84 reports is outside the verified scope.

## Work from a source checkout

```sh
git clone https://github.com/lyullee/pressure-vessel-core.git
cd pressure-vessel-core
python -B tools/check_public_boundary.py --checkout
python -B -m unittest discover -s tests -v
```

Run the boundary check before building the package in that checkout.
For an editable install, run `python -m pip install -e .`. To extend the
library, add the rule in its module, register the selector and clause
references, and test normal inputs, missing evidence and boundary conditions.
Use fictional data in contributions and examples.

## License and citation

The implementation, documentation and examples use the [MIT License](LICENSE).
For this version, cite **PressureVesselCore contributors (2026).
PressureVesselCore (Version 0.1.0) [Computer software]. Zenodo.**
[DOI 10.5281/zenodo.24891668](https://doi.org/10.5281/zenodo.24891668) · [CITATION.cff](CITATION.cff)
