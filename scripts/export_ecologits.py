"""Export the EcoLogits per-call estimates used by the study (optional step).

Needs `pip install ecologits==0.12.0`. The result is stored in
data/ecologits_export.json so that run.py works without EcoLogits.
"""
import json
from importlib.metadata import version
from pathlib import Path

from ecologits.estimations import text_impacts

MODELS = [
    "anthropic/claude-sonnet-4-6",
    "openai/gpt-4o",
    "google/gemini-2.5-flash",
    "google/gemini-3.1-pro-preview",
]
FORMATS = {"short": (100, 300), "medium": (1000, 1000)}


def bounds(value):
    """Return [min, max] for a scalar or an EcoLogits range."""
    low = getattr(value, "min", value)
    high = getattr(value, "max", value)
    return [float(low), float(high)]


def main():
    export = {"ecologits_version": version("ecologits"), "export_date": "2026-12-12",
              "defaults": "provider data centre location (USA) and PUE", "models": {}}
    for model in MODELS:
        export["models"][model] = {}
        for name, (n_in, n_out) in FORMATS.items():
            r = text_impacts(model, n_in, n_out)
            if r.has_errors:
                raise SystemExit(f"{model}: {[e.code for e in r.errors]}")
            export["models"][model][name] = {
                "input_tokens": n_in, "output_tokens": n_out,
                "energy_kwh": bounds(r.energy.value),
                "gwp_kg": bounds(r.gwp.value), "pe_mj": bounds(r.pe.value),
                "adpe_kgsbeq": bounds(r.adpe.value), "water_l": bounds(r.wcf.value),
                "usage_gwp_kg": bounds(r.usage.gwp.value),
                "embodied_gwp_kg": bounds(r.embodied.gwp.value),
                "usage_pe_mj": bounds(r.usage.pe.value),
                "embodied_pe_mj": bounds(r.embodied.pe.value),
                "warnings": [w.code for w in (r.warnings or [])],
            }
    path = Path(__file__).resolve().parents[1] / "data" / "ecologits_export.json"
    path.write_text(json.dumps(export, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
