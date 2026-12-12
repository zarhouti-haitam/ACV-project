"""Checks of the key results. Run with: python -m pytest"""
import json
from pathlib import Path

import pytest

from lca import model as M
from lca import parameters as P

NO_AI = M.impacts(P.BASE, "no_ai")
AI = M.impacts(P.BASE, "with_ai")


def test_assignment_volumes():
    assert M.pc_hours(P.BASE, 0.25) == 750
    assert M.project_tokens(P.BASE, P.BASE.with_ai) == 280_000


def test_hand_computed_pc_and_training():
    # 1000 h x 30 W = 30 kWh ; 5 x 200/7500 x 181 kg
    assert NO_AI["pc_use"][0] == pytest.approx(30 * 0.05)
    assert NO_AI["pc_fab"][0] == pytest.approx(5 * 200 / 7500 * 181)
    assert NO_AI["pc_fab"][1] == pytest.approx(5 * 200 / 7500 * 3543)
    assert M.training_gpu_h(P.BASE, P.BASE.with_ai) == pytest.approx(2.8)
    assert AI["ai_training"][0] == pytest.approx(2.8 * 0.4 * 1.3 * 1.2 * 0.4)


def test_reference_totals():
    assert M.climate(NO_AI) == pytest.approx(25.809, abs=1e-3)
    assert M.climate(AI) == pytest.approx(20.255, abs=1e-3)
    assert M.primary(NO_AI) == pytest.approx(756.1, abs=0.1)
    assert M.primary(AI) == pytest.approx(587.4, abs=0.1)


def test_missing_primary_is_not_zero():
    assert M.missing_primary(AI) == ["ai_gpu", "ai_host", "ai_dc"]
    assert M.missing_primary(NO_AI) == []
    full = M.impacts(P.with_(PRIMAIRE_GPU_MJ_PAR_GPU_H=1.0,
                             PRIMAIRE_DC_PRODUCTION_MJ=1e9), "with_ai")
    assert M.missing_primary(full) == []
    assert M.primary(full) > M.primary(AI)


@pytest.mark.parametrize("indicator", ["climate", "primary"])
@pytest.mark.parametrize("model", list(P.MODELS))
def test_tipping_point_equalises_both_scenarios(indicator, model):
    p = P.with_(model=model)
    g = M.tipping(p, indicator)
    total = M.TOTALS[indicator]
    assert total(M.impacts(p, "with_ai", g)) == pytest.approx(
        total(M.impacts(p, "no_ai")))


def test_conclusions():
    assert M.gain(P.BASE, "climate") > 0
    assert M.gain(P.with_(g=0.0), "climate") < 0
    assert M.gain(P.with_(lifetime_tokens=1e10), "climate") < 0
    assert M.gain(P.with_(pc_fab_follows_hours=False), "climate") < 0


def test_ecologits_export_is_usable():
    path = Path(__file__).resolve().parents[1] / "data" / "ecologits_export.json"
    export = json.loads(path.read_text(encoding="utf-8"))
    for per_call in export["models"].values():
        t = M.ecologits_impacts(P.BASE, per_call)
        assert t["ai_inference"][0] > 0 and t["ai_inference"][1] > 0
        assert M.climate(t) < M.climate(NO_AI)
