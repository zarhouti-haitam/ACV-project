"""Every parameter of the study, in one place, with its source.

Status tags
  [ASSIGNMENT] activity data imposed by the teacher's assignment
  [SHEET]      value or teaching convention from the course data sheet
  [PUBLISHED]  value taken from a published source
  [OWN]        our own assumption
"""
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Activity:
    """Volumes for one delivered application, team totals."""
    searches: int
    doc_pages: int
    data_gb: float
    short_calls: int
    medium_calls: int


@dataclass(frozen=True)
class ModelEnergy:
    """Inference energy per call in Wh, PUE included: mean and std. dev."""
    short_wh: float
    medium_wh: float
    short_sd: float = 0.0
    medium_sd: float = 0.0


# [PUBLISHED] Jegham et al. 2025, arXiv:2505.09598v6, table 4 (mean +/- sd)
MODELS = {
    "Claude 3.7 Sonnet": ModelEnergy(0.950, 2.989, 0.040, 0.201),
    "LLaMA 3.1 8B": ModelEnergy(0.052, 0.172, 0.008, 0.015),
    "GPT-4.1": ModelEnergy(0.871, 3.161, 0.302, 0.515),
    "Claude 3.5 Haiku": ModelEnergy(0.975, 4.464, 0.063, 0.283),
    "o3": ModelEnergy(1.177, 5.153, 0.224, 2.107),
    "DeepSeek-R1": ModelEnergy(19.251, 24.596, 9.449, 9.400),  # DeepSeek host
    # small model used by improvement measure A
    "GPT-4.1 nano": ModelEnergy(0.207, 0.575, 0.047, 0.108),
}
# models compared with the reference (GPT-4.1 nano is only used by measure A)
COMPARED_MODELS = ("LLaMA 3.1 8B", "GPT-4.1", "Claude 3.7 Sonnet",
                   "Claude 3.5 Haiku", "o3", "DeepSeek-R1")
REFERENCE_MODEL = "Claude 3.7 Sonnet"   # course sheet model, mid-range here


@dataclass(frozen=True)
class Params:
    # --- activity [ASSIGNMENT] ---
    developers: int = 5
    hours_per_dev_no_ai: float = 200.0
    g: float = 0.25                      # reference time gain
    no_ai: Activity = Activity(800, 1200, 8.0, 0, 0)
    with_ai: Activity = Activity(300, 600, 4.5, 200, 100)
    short_in: int = 100
    short_out: int = 300
    medium_in: int = 1000
    medium_out: int = 1000

    # --- laptop ---
    pc_power_kw: float = 0.030           # [SHEET] convention
    pc_lifetime_years: float = 5         # [SHEET] convention
    pc_hours_per_year: float = 1500      # [SHEET] convention
    pc_embodied_kg: float = 181.0        # [PUBLISHED] Boavizta example (S6)
    pc_embodied_mj: float = 3543.0       # [PUBLISHED] Senat/Citizing 2020 p.96 (S13)
    pc_fab_follows_hours: bool = True    # [SHEET] allocation by hours of use

    # --- climate factors, kg CO2e/kWh ---
    ef_pc: float = 0.050                 # [SHEET] low-carbon fallback
    ef_remote: float = 0.400             # [SHEET] network, web, AI fallback

    # --- primary energy factors, MJ/kWh ---
    pe_pc: float = 9.3135                # [PUBLISHED] EcoLogits mix, FRA (S12)
    pe_remote: float = 9.6884            # [PUBLISHED] EcoLogits mix, USA (S12)

    # --- web services ---
    network_kwh_per_gb: float = 0.010    # [SHEET] fallback, access included
    doc_wh_per_page: float = 0.10        # [SHEET] fallback
    search_wh: float = 0.30              # [PUBLISHED] Google 2009 (S1), historical

    # --- AI inference ---
    model: str = REFERENCE_MODEL
    inference_scale: float = 1.0         # multiplier used in sensitivity only

    # --- AI training, hardware, construction ---
    training_gpu_h: float = 1_000_000    # [SHEET] fictitious budget
    lifetime_tokens: float = 1e11        # [SHEET] tokens served by the model
    gpu_train_kw: float = 0.400          # [PUBLISHED] ADEME GPU report p.41
    gpu_infer_kw: float = 0.125          # [PUBLISHED] ADEME GPU report p.41
    host_power_share: float = 0.30       # [SHEET]
    pue: float = 1.2                     # [SHEET]
    gpu_hw_kg_per_h: float = 0.005381    # [PUBLISHED] ADEME GPU report table 20
    host_hw_share: float = 0.50          # [SHEET]
    dc_total_kg: float = 12_600_000      # [PUBLISHED] Data4/APL DC19, 20 years
    dc_production_share: float = 0.39    # [PUBLISHED] Data4/APL
    dc_it_kw: float = 5000               # [PUBLISHED] Data4/APL
    dc_life_years: float = 20            # [PUBLISHED] Data4/APL
    dc_occupancy: float = 0.70           # [SHEET]

    # --- primary energy of AI hardware and construction: NOT DOCUMENTED ---
    PRIMAIRE_GPU_MJ_PAR_GPU_H: float | None = None   # MJ/GPU.h excluding use
    PRIMAIRE_DC_PRODUCTION_MJ: float | None = None   # MJ, whole centre, no servers

    # --- other indicator [PUBLISHED] ADEME GPU report table 20 ---
    gpu_adpe_kgsb_per_h: float = 2.30e-7


BASE = Params()

# Scenarios of the assignment
G_VALUES = (-0.25, 0.0, 0.10, 0.25, 0.50)
TOKEN_VALUES = (1e10, 1e11, 1e12)
OCCUPANCY_VALUES = (0.40, 0.70, 0.90)

# One-at-a-time sensitivity: label -> (field, low, high). [OWN] ranges, except
# the low climate factors (EcoLogits FRA 0.04144, S12).
OAT_RANGES = {
    "Puissance du PC (15 à 45 W)": ("pc_power_kw", 0.015, 0.045),
    "Fabrication du PC (130 à 300 kgCO$_2$e)": ("pc_embodied_kg", 130, 300),
    "Durée de vie du PC (7 à 3 ans)": ("pc_lifetime_years", 7, 3),
    "Facteur PC (0,041 à 0,40 kg/kWh)": ("ef_pc", 0.04144, 0.40),
    "Facteur distant (0,04 à 0,70 kg/kWh)": ("ef_remote", 0.04144, 0.70),
    "Énergie d'inférence (×0,5 à ×10)": ("inference_scale", 0.5, 10),
    "Tokens servis (1000 à 10 milliards)": ("lifetime_tokens", 1e12, 1e10),
    "Occupation du centre (90 à 40 %)": ("dc_occupancy", 0.90, 0.40),
    "Réseau (0,005 à 0,06 kWh/Go)": ("network_kwh_per_gb", 0.005, 0.06),
    "Recherche (0,03 à 3 Wh)": ("search_wh", 0.03, 3.0),
    "Page de documentation (0,02 à 0,5 Wh)": ("doc_wh_per_page", 0.02, 0.5),
}

# Improvement measures [OWN]
SOBER_SHORT_MODEL = "GPT-4.1 nano"   # short calls routed to a small model
SOBER_TOKEN_CUT = 0.30               # 30 % fewer tokens per call (less context)
LONG_LIFETIME_YEARS = 7


def with_(**changes) -> Params:
    """Return the reference parameters with some fields changed."""
    return replace(BASE, **changes)
