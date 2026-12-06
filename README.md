# PressureVesselCore

PressureVesselCore is a Python library for selected calculations and
recorded-evidence checks against ASME BPVC Section VIII, Division 1 (2017).

| Selectors | Scope |
| --- | --- |
| `ug16.corroded_dimension` | Dimensions after specified corrosion losses |
| `ug23.*` | Stress limits with caller-supplied material values |
| `ug27.*`, `app1.thickness`, `app1.pressure` | Internal-pressure formulas and selected Mandatory Appendix 1 alternatives |
| `ug28.*` | Trial external pressure, qualified support length, and related checks |
| `ug32.*` | Selected formed-head calculations and details |
| `ug37.*`, `ug40.*` | Selected opening reinforcement calculations and evidence checks |
| `ug84.acceptance` | Impact-test acceptance using supplied specimen measurements and criteria |
| `ug99.*`, `ug100.*`, `ug102.gage` | Selected pressure-test and gage checks |

`SUPPORTED_SELECTORS` lists the exact 37 selectors in v0.1.0.
The library has no runtime dependencies beyond Python 3.10 or newer.

## Install

Download the wheel from [GitHub Releases](https://github.com/lyullee/pressure-vessel-core/releases/tag/v0.1.0).

```sh
python -m pip install pressure_vessel_core-0.1.0-py3-none-any.whl
```

To install from a source checkout, run the following in the project directory.

```sh
python -m pip install .
```

## Calculate required shell thickness

This fictional example uses MPa and mm. The result is the required
circumferential pressure thickness for the inputs shown.

```python
from pressure_vessel_core import dispatch

inputs = {
    "pressure_mpa": 1.0,
    "radius_mm": 500.0,
    "stress_mpa": 120.0,
    "efficiency": 0.9,
}
result = dispatch("ug27.c1", inputs)
assert round(result["required_thickness_mm"], 3) == 4.655
print(f'{result["required_thickness_mm"]:.3f} mm')
```

## Record a repeatable run

Keep the input and result together with the package version. The result
includes the selector, the edition and the clause references.

```python
import json
from importlib.metadata import version
from pathlib import Path

from pressure_vessel_core import dispatch

runs = []
for pressure in (0.8, 1.0):
    inputs = {"pressure_mpa": pressure, "radius_mm": 500.0, "stress_mpa": 120.0, "efficiency": 0.9}
    result = dispatch("ug27.c1", inputs)
    runs.append({"input": inputs, "result": result})
record = {"package_version": version("pressure-vessel-core"), "runs": runs}
Path("pressure-run.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
```

## External inputs and interpretation

Supply material selections and stress data to `ug23.tensile`. Supply the
applicable material basis, curve points, and any required Figure G reading to
`ug28.pressure`. Supply specimen data and the applicable acceptance basis
to `ug84.acceptance`. Keep the source, edition, material identity and units
with the inputs. Missing required inputs can produce a `HOLD` result.
Consult the applicable clauses and review outstanding checks before using a
calculation in an engineering decision.

The library covers individual rules and reads chart and table values supplied
by the caller. The synthetic tests exercise input handling and calculation
paths. Direct comparison against the applicable 2017 Section II Part D
external-pressure figures and specimen-level 2017 UG-84 reports is outside
the verified scope.

See [NOTICE](NOTICE.md) for the source-data boundaries.

## API

Call `dispatch(selector, inputs)` with a selector from `SUPPORTED_SELECTORS`
and a JSON-compatible dictionary of arguments. Results include the edition,
selector, and clause references. Inspect `status` or `formula_status` along
with any missing inputs or pending checks. An unknown selector, unsupported
edition, or invalid value raises `ValueError`. Incompatible argument types
or call arguments can raise `TypeError`.

## Verify a source checkout

```sh
python -B tools/check_public_boundary.py --checkout
python -B -m unittest discover -s tests -v
```

To extend the package, define the calculation in its rule module, add a
selector and source reference in `pressure_vessel_core/__init__.py`, and
exercise the result with fictional inputs.

## License and citation

The code and project documentation use the [MIT License](LICENSE).
To cite v0.1.0, use [CITATION.cff](CITATION.cff).
