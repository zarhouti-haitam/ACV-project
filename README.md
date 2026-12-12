# LCA of a web project built with or without generative AI

Authors: Haitam Zahrouti and Corentin Le Bail, INSA Rouen Normandie, 2026-2027.

Calculator for a university project: five developers build a room-booking web
app. It compares the climate change potential (kg CO2e) and primary energy (MJ)
of building it without and with generative AI.

## Run

    pip install -r requirements.txt     # Python 3.10 or later
    python run.py                       # writes CSV, figures and LaTeX tables to outputs/
    python -m pytest                    # checks the key results

## Layout

| Path | Content |
|---|---|
| `lca/parameters.py` | every parameter, with its source and status |
| `lca/model.py` | pure calculation functions |
| `run.py` | scenarios, sensitivity analyses, tables and figures |
| `data/ecologits_export.json` | EcoLogits 0.12.0 per-call estimates (export of 2026-12-12) |
| `scripts/export_ecologits.py` | regenerates that export (needs `ecologits==0.12.0`) |
| `outputs/` | generated CSV (dot decimal separator), PDF/PNG figures, LaTeX fragments |
| `tests/` | tests |

## Reading the results

- The primary energy of AI hardware and datacentre construction is not
  documented. It stays `None`, so the AI primary total is a **subtotal** and the
  primary tipping point is **provisional**. Two optional parameters complete it:
  `PRIMAIRE_GPU_MJ_PAR_GPU_H` and `PRIMAIRE_DC_PRODUCTION_MJ`.
- Training budget, tokens served and several factors are teaching conventions.
  They are not supplier data.

Figures use Georgia if installed, otherwise Gelasio (same metrics).
