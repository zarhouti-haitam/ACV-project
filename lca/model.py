"""Pure calculation functions. No file access, no global state is modified.

An impact table is a dict: item -> (climate in kg CO2e, primary energy in MJ).
A primary energy of None means "not documented", never zero.
"""
from dataclasses import replace

from .parameters import MODELS, Activity, ModelEnergy, Params

PC_ITEMS = ("pc_fab", "pc_use")
WEB_ITEMS = ("network", "search", "docs")
AI_ITEMS = ("ai_inference", "ai_training", "ai_gpu", "ai_host", "ai_dc")
ITEMS = PC_ITEMS + WEB_ITEMS + AI_ITEMS


def pc_hours(p: Params, g: float) -> float:
    """Total team PC-hours."""
    return p.developers * p.hours_per_dev_no_ai * (1 - g)


def pc_impacts(p: Params, g: float) -> dict:
    hours = pc_hours(p, g)
    use_kwh = hours * p.pc_power_kw
    fab_hours = hours if p.pc_fab_follows_hours else pc_hours(p, 0)
    share = fab_hours / (p.pc_lifetime_years * p.pc_hours_per_year)  # PC units
    return {
        "pc_fab": (share * p.pc_embodied_kg, share * p.pc_embodied_mj),
        "pc_use": (use_kwh * p.ef_pc, use_kwh * p.pe_pc),
    }


def remote(p: Params, kwh: float) -> tuple:
    """Climate and primary energy of electricity used away from the team."""
    return kwh * p.ef_remote, kwh * p.pe_remote


def web_kwh(p: Params, a: Activity) -> dict:
    return {
        "network": a.data_gb * p.network_kwh_per_gb,
        "search": a.searches * p.search_wh / 1000,
        "docs": a.doc_pages * p.doc_wh_per_page / 1000,
    }


def project_tokens(p: Params, a: Activity) -> float:
    return (a.short_calls * (p.short_in + p.short_out)
            + a.medium_calls * (p.medium_in + p.medium_out))


def inference_kwh(p: Params, a: Activity, m: ModelEnergy | None = None) -> float:
    m = m or MODELS[p.model]
    wh = a.short_calls * m.short_wh + a.medium_calls * m.medium_wh
    return wh * p.inference_scale / 1000


def training_gpu_h(p: Params, a: Activity) -> float:
    return p.training_gpu_h * project_tokens(p, a) / p.lifetime_tokens


def training_kwh(p: Params, a: Activity) -> float:
    return (training_gpu_h(p, a) * p.gpu_train_kw
            * (1 + p.host_power_share) * p.pue)


def inference_gpu_h(p: Params, kwh: float) -> float:
    """Energy-equivalent A100 GPU.h: a convention, not measured GPU time."""
    return kwh / (p.pue * (1 + p.host_power_share) * p.gpu_infer_kw)


def dc_share(p: Params, total_kwh: float) -> float:
    """Fraction of the centre's lifetime IT energy used by the project."""
    it_kwh = total_kwh / p.pue
    capacity = p.dc_it_kw * p.dc_life_years * 8760 * p.dc_occupancy
    return it_kwh / capacity


def _primary(factor, quantity):
    return None if factor is None else factor * quantity


def ai_impacts(p: Params, a: Activity, *, inference_energy_kwh=None,
               inference_total=None) -> dict:
    """AI items.

    By default inference comes from MODELS[p.model]. When `inference_total`
    (climate, primary energy) is given, it already includes the inference
    hardware (EcoLogits), so only training hardware is added.
    """
    e_inf = (inference_kwh(p, a) if inference_energy_kwh is None
             else inference_energy_kwh)
    e_train = training_kwh(p, a)
    gpu_h = training_gpu_h(p, a)
    if inference_total is None:
        inference_total = remote(p, e_inf)
        gpu_h += inference_gpu_h(p, e_inf)
    share = dc_share(p, e_inf + e_train)
    gpu_kg = gpu_h * p.gpu_hw_kg_per_h
    gpu_mj = _primary(p.PRIMAIRE_GPU_MJ_PAR_GPU_H, gpu_h)
    if gpu_h == 0:
        gpu_mj = 0.0
    dc_mj = _primary(p.PRIMAIRE_DC_PRODUCTION_MJ, share)
    if share == 0:
        dc_mj = 0.0
    return {
        "ai_inference": inference_total,
        "ai_training": remote(p, e_train),
        "ai_gpu": (gpu_kg, gpu_mj),
        "ai_host": (gpu_kg * p.host_hw_share,
                    None if gpu_mj is None else gpu_mj * p.host_hw_share),
        "ai_dc": (p.dc_total_kg * p.dc_production_share * share, dc_mj),
    }


def impacts(p: Params, scenario: str, g: float | None = None) -> dict:
    """Impact table of scenario "no_ai" or "with_ai" (g defaults to p.g)."""
    if scenario == "no_ai":
        a, g = p.no_ai, 0.0
    elif scenario == "with_ai":
        a, g = p.with_ai, p.g if g is None else g
    else:
        raise ValueError(f"unknown scenario: {scenario}")
    table = pc_impacts(p, g)
    table.update({k: remote(p, v) for k, v in web_kwh(p, a).items()})
    table.update(ai_impacts(p, a))
    return table


def climate(table: dict, items=ITEMS) -> float:
    return sum(table[i][0] for i in items)


def primary(table: dict, items=ITEMS) -> float:
    """Sum of the documented primary energy (a subtotal if items are None)."""
    return sum(table[i][1] for i in items if table[i][1] is not None)


def missing_primary(table: dict) -> list:
    return [i for i in ITEMS if table[i][1] is None]


TOTALS = {"climate": climate, "primary": primary}


def tipping_point(total_no_ai: float, with_ai_g0: float, with_ai_g1: float) -> float:
    """g* such that with-AI equals no-AI, impacts being linear in g."""
    slope = with_ai_g0 - with_ai_g1
    if slope == 0:
        raise ValueError("impact does not depend on g: no tipping point")
    return (with_ai_g0 - total_no_ai) / slope


def tipping(p: Params, indicator: str) -> float:
    total = TOTALS[indicator]
    return tipping_point(total(impacts(p, "no_ai")),
                         total(impacts(p, "with_ai", 0.0)),
                         total(impacts(p, "with_ai", 1.0)))


def gain(p: Params, indicator: str) -> float:
    """Saving of AI against no-AI at p.g (positive: AI is favourable)."""
    total = TOTALS[indicator]
    return total(impacts(p, "no_ai")) - total(impacts(p, "with_ai"))


def ecologits_impacts(p: Params, per_call: dict, g: float | None = None) -> dict:
    """With-AI table using EcoLogits per-call results (mean of the range)."""
    a = p.with_ai

    def total(key):
        mid = {f: sum(per_call[f][key]) / 2 for f in ("short", "medium")}
        return a.short_calls * mid["short"] + a.medium_calls * mid["medium"]

    table = impacts(p, "with_ai", g)
    table.update(ai_impacts(p, a, inference_energy_kwh=total("energy_kwh"),
                            inference_total=(total("gwp_kg"), total("pe_mj"))))
    return table


def sober_ai_table(p: Params, short_model: str, token_cut: float) -> dict:
    """Measure A: short calls on a small model, fewer tokens per call.

    Inference energy is scaled linearly with tokens [OWN]; training is
    allocated on tokens, so it falls in the same proportion.
    """
    a, keep = p.with_ai, 1 - token_cut
    small, ref = MODELS[short_model], MODELS[p.model]
    kwh = keep * (a.short_calls * small.short_wh
                  + a.medium_calls * ref.medium_wh) / 1000
    lean = replace(p, short_in=p.short_in * keep, short_out=p.short_out * keep,
                   medium_in=p.medium_in * keep, medium_out=p.medium_out * keep)
    table = impacts(p, "with_ai")
    table.update(ai_impacts(lean, a, inference_energy_kwh=kwh))
    return table
