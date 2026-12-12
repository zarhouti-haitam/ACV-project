#!/usr/bin/env python3
"""Reproduce every number, table and figure of the report.

    python run.py                  # writes into outputs/
"""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

from lca import parameters as P
from lca import model as M

ROOT = Path(__file__).resolve().parent
DEEP, LIGHT, GREY, PALE, NAVY = "#1F5FBF", "#4AA3DF", "#6E6E6E", "#B9D7F0", "#0E2F66"

LABELS = {
    "pc_fab": "PC : part de fabrication",
    "pc_use": "PC : électricité d'usage",
    "network": "Réseau et accès",
    "search": "Recherche web",
    "docs": "Hébergement de la documentation",
    "ai_inference": "IA : inférence",
    "ai_training": "IA : entraînement",
    "ai_gpu": "IA : fabrication des GPU",
    "ai_host": "IA : fabrication des serveurs hôtes",
    "ai_dc": "IA : construction du centre de données",
}


# ------------------------------------------------------------------ helpers
def fr(x, digits=2, signed=False):
    """French number for LaTeX: decimal comma, thin space for thousands."""
    if x is None:
        return "n.d."
    if round(x, digits) == 0:
        x = 0.0
    s = f"{x:+,.{digits}f}" if signed else f"{x:,.{digits}f}"
    s = s.replace(",", "\u0000").replace(".", "{,}").replace("\u0000", "\\,")
    return "\\ensuremath{" + s + "}"


def sig(x, n=2):
    """French number with n significant digits (small values)."""
    if x is None:
        return "n.d."
    if x == 0:
        return "\\ensuremath{0}"
    from math import floor, log10
    return fr(x, max(0, n - 1 - floor(log10(abs(x)))))


def pct(x, digits=1):
    return fr(100 * x, digits) + "~\\%"


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def table(path, spec, header, rows):
    body = [f"\\begin{{tabular}}{{{spec}}}", "\\toprule",
            " & ".join(header) + r" \\", "\\midrule"]
    for r in rows:
        body.append("\\midrule" if r is None else " & ".join(r) + r" \\")
    body += ["\\bottomrule", "\\end{tabular}"]
    path.write_text("\n".join(body) + "\n", encoding="utf-8")


def style():
    for name in ("Gelasio-Regular.otf", "Gelasio-Italic.otf", "Gelasio-Bold.otf"):
        for f in Path("/usr/share/texlive").rglob(name):
            font_manager.fontManager.addfont(str(f))
    have = {f.name for f in font_manager.fontManager.ttflist}
    plt.rcParams.update({
        "font.family": ["Georgia" if "Georgia" in have else "Gelasio", "DejaVu Serif"],
        "mathtext.fontset": "custom", "mathtext.rm": "Gelasio", "mathtext.it": "Gelasio:italic", "mathtext.cal": "Gelasio:italic",
        "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": GREY, "axes.labelcolor": "#333333",
        "xtick.color": GREY, "ytick.color": GREY, "axes.formatter.use_locale": False,
        "legend.frameon": False, "pdf.fonttype": 42,
    })


def comma(x, digits=0):
    return f"{x:.{digits}f}".replace(".", ",")


def save(fig, out, name):
    for ext in ("pdf", "png"):
        fig.savefig(out / f"{name}.{ext}", dpi=200, bbox_inches="tight",
                    metadata={"CreationDate": None} if ext == "pdf" else None)
    plt.close(fig)


# ------------------------------------------------------------------ main
def main(out: Path):
    csv_dir, fig_dir, tex = out / "csv", out / "figures", out / "latex"
    for d in (csv_dir, fig_dir, tex):
        d.mkdir(parents=True, exist_ok=True)
    style()
    b = P.BASE
    eco = json.loads((ROOT / "data" / "ecologits_export.json").read_text(encoding="utf-8"))
    na, ai = M.impacts(b, "no_ai"), M.impacts(b, "with_ai")
    tot = {"na_c": M.climate(na), "ai_c": M.climate(ai),
           "na_e": M.primary(na), "ai_e": M.primary(ai)}
    gstar_c, gstar_e = M.tipping(b, "climate"), M.tipping(b, "primary")
    macros = {}

    # --- 1. results per item --------------------------------------------
    write_csv(csv_dir / "results_per_item.csv",
              ["item", "no_ai_kgCO2e", "with_ai_kgCO2e", "no_ai_MJ", "with_ai_MJ"],
              [[i, na[i][0], ai[i][0], na[i][1], ai[i][1]] for i in M.ITEMS])

    def cell(v, f):
        return r"\textit{n.d.}" if v is None else f(v)

    def c_fmt(v):
        return "\\ensuremath{0}" if v == 0 else (fr(v) if v >= 0.095 else sig(v))

    def e_fmt(v):
        return "\\ensuremath{0}" if v == 0 else (fr(v, 1) if v >= 0.95 else sig(v))

    rows = [[LABELS[i], cell(na[i][0], c_fmt), cell(ai[i][0], c_fmt),
             cell(na[i][1], e_fmt), cell(ai[i][1], e_fmt)] for i in M.ITEMS]
    rows += [None,
             [r"\textbf{Total climat / sous-total primaire}", fr(tot["na_c"]),
              fr(tot["ai_c"]), fr(tot["na_e"], 1), fr(tot["ai_e"], 1)]]
    table(tex / "tab_results.tex", "@{}lrrrr@{}",
          ["Poste", r"\makecell[r]{Sans IA\\kgCO$_2$e}", r"\makecell[r]{Avec IA\\kgCO$_2$e}",
           r"\makecell[r]{Sans IA\\MJ}", r"\makecell[r]{Avec IA\\MJ}"], rows)

    # manufacturing versus use
    groups = {
        "Fabrication des PC": ("pc_fab",), "Usage des PC": ("pc_use",),
        "Réseau, recherche, documentation (électricité)": M.WEB_ITEMS,
        "IA : électricité (inférence et entraînement)": ("ai_inference", "ai_training"),
        "IA : fabrication (GPU et serveurs)": ("ai_gpu", "ai_host"),
        "IA : construction du centre": ("ai_dc",),
    }
    rows = []
    for name, items in groups.items():
        miss = any(ai[i][1] is None for i in items)
        rows.append([name, c_fmt(M.climate(ai, items)),
                     pct(M.climate(ai, items) / tot["ai_c"], 2 if M.climate(ai, items) / tot["ai_c"] < .01 else 1),
                     r"\textit{n.d.}" if miss else e_fmt(M.primary(ai, items))])
    table(tex / "tab_groups.tex", "@{}lrrr@{}",
          ["Famille (scénario avec IA)", r"kgCO$_2$e", "Part", "MJ"], rows)

    # --- 2. models ------------------------------------------------------
    model_rows, csv_rows, compared = [], [], []
    for name in P.COMPARED_MODELS:
        p = P.with_(model=name)
        t = M.impacts(p, "with_ai")
        gc, ge = M.tipping(p, "climate"), M.tipping(p, "primary")
        e_inf = M.inference_kwh(p, p.with_ai)
        model_rows.append([name, fr(1000 * e_inf, 0), fr(M.climate(t)),
                           fr(M.primary(t), 1), pct(gc), pct(ge)])
        csv_rows.append([name, 1000 * e_inf, M.climate(t), M.primary(t), gc, ge])
        compared.append((name, M.climate(t, M.AI_ITEMS), t["ai_inference"][0], gc))
    table(tex / "tab_models.tex", "@{}lrrrrr@{}",
          ["Modèle (inférence)", r"\makecell[r]{Inférence\\Wh}", r"\makecell[r]{Total\\kgCO$_2$e}",
           r"\makecell[r]{Sous-total\\MJ}", r"\makecell[r]{$g^*$\\climat}",
           r"\makecell[r]{$g^*$\\primaire}"], model_rows)
    write_csv(csv_dir / "models.csv",
              ["model", "inference_Wh", "total_kgCO2e", "subtotal_MJ", "gstar_climate", "gstar_primary"],
              csv_rows)

    # EcoLogits
    eco_rows, eco_csv = [], []
    for mid, per_call in eco["models"].items():
        t = M.ecologits_impacts(b, per_call)
        t0, t1 = M.ecologits_impacts(b, per_call, 0.0), M.ecologits_impacts(b, per_call, 1.0)
        gc = M.tipping_point(tot["na_c"], M.climate(t0), M.climate(t1))
        ge = M.tipping_point(tot["na_e"], M.primary(t0), M.primary(t1))

        def proj(key, idx):
            return (200 * per_call["short"][key][idx] + 100 * per_call["medium"][key][idx])

        short = mid.split("/")[1].replace("-preview", "")
        kwh = [proj("energy_kwh", i) for i in (0, 1)]
        gwp = [proj("gwp_kg", i) for i in (0, 1)]
        pe = [proj("pe_mj", i) for i in (0, 1)]
        emb = proj("embodied_gwp_kg", 0)
        water = [proj("water_l", i) for i in (0, 1)]
        eco_rows.append([r"\texttt{" + short + "}",
                         fr(1000 * kwh[0], 0) + "--" + fr(1000 * kwh[1], 0),
                         fr(gwp[0]) + "--" + fr(gwp[1]), fr(pe[0], 1) + "--" + fr(pe[1], 1),
                         fr(emb, 3), pct(gc), pct(ge)])
        eco_csv.append([mid, 1000 * kwh[0], 1000 * kwh[1], *gwp, *pe, emb, *water,
                        M.climate(t), M.primary(t), gc, ge])
    table(tex / "tab_ecologits.tex", "@{}lrrrrrr@{}",
          ["Modèle", "Wh", r"kgCO$_2$e", "MJ", r"\makecell[r]{dont fab.\\kgCO$_2$e}",
           r"\makecell[r]{$g^*$\\climat}", r"\makecell[r]{$g^*$\\primaire}"], eco_rows)
    write_csv(csv_dir / "ecologits.csv",
              ["model", "Wh_min", "Wh_max", "kgCO2e_min", "kgCO2e_max", "MJ_min", "MJ_max",
               "embodied_kgCO2e", "water_L_min", "water_L_max", "total_kgCO2e_mid",
               "subtotal_MJ_mid", "gstar_climate", "gstar_primary"], eco_csv)
    macros["WaterLow"] = fr(min(r[8] for r in eco_csv), 1)
    macros["WaterHigh"] = fr(max(r[9] for r in eco_csv), 1)

    # --- 3. sensitivity to g --------------------------------------------
    rows, csv_rows = [], []
    rows.append(["Référence sans IA", fr(1000, 0), fr(tot["na_c"]), "--", fr(tot["na_e"], 1), "--"])
    rows.append(None)
    for g in P.G_VALUES:
        t = M.impacts(b, "with_ai", g)
        c, e = M.climate(t), M.primary(t)
        rows.append(["$g = " + fr(g) + "$", fr(M.pc_hours(b, g), 0), fr(c),
                     fr(c - tot["na_c"], signed=True), fr(e, 1), fr(e - tot["na_e"], 1, signed=True)])
        csv_rows.append([g, M.pc_hours(b, g), c, c - tot["na_c"], e, e - tot["na_e"]])
    table(tex / "tab_g.tex", "@{}lrrrrr@{}",
          ["Scénario", "PC$\\cdot$h", r"kgCO$_2$e", r"$\Delta$ kgCO$_2$e", "MJ", r"$\Delta$ MJ"], rows)
    write_csv(csv_dir / "sensitivity_g.csv",
              ["g", "pc_hours", "kgCO2e", "delta_kgCO2e", "MJ_subtotal", "delta_MJ"], csv_rows)

    # --- 4. tokens and occupancy ----------------------------------------
    rows, csv_rows = [], []
    for n in P.TOKEN_VALUES:
        p = P.with_(lifetime_tokens=n)
        t = M.impacts(p, "with_ai")
        gc, ge = M.tipping(p, "climate"), M.tipping(p, "primary")
        label = {1e10: "10", 1e11: "100", 1e12: "1\\,000"}[n]
        rows.append([f"${label}$ milliards", fr(M.training_gpu_h(p, p.with_ai)),
                     c_fmt(t["ai_training"][0]), c_fmt(t["ai_gpu"][0] + t["ai_host"][0]),
                     fr(M.climate(t)), fr(M.primary(t), 1), pct(gc), pct(ge)])
        csv_rows.append([n, M.training_gpu_h(p, p.with_ai), t["ai_training"][0],
                         t["ai_gpu"][0] + t["ai_host"][0], M.climate(t), M.primary(t), gc, ge])
    table(tex / "tab_tokens.tex", "@{}lrrrrrrr@{}",
          ["Tokens servis", r"\makecell[r]{GPU$\cdot$h\\entraîn.}", r"\makecell[r]{Entraîn.\\kgCO$_2$e}",
           r"\makecell[r]{Matériel\\kgCO$_2$e}", r"\makecell[r]{Total\\kgCO$_2$e}",
           r"\makecell[r]{Sous-total\\MJ}", r"\makecell[r]{$g^*$\\climat}",
           r"\makecell[r]{$g^*$\\primaire}"], rows)
    write_csv(csv_dir / "tokens.csv",
              ["lifetime_tokens", "training_gpu_h", "training_kgCO2e", "ai_hardware_kgCO2e",
               "total_kgCO2e", "subtotal_MJ", "gstar_climate", "gstar_primary"], csv_rows)
    csv_rows = []
    for occ in P.OCCUPANCY_VALUES:
        p = P.with_(dc_occupancy=occ)
        t = M.impacts(p, "with_ai")
        csv_rows.append([occ, t["ai_dc"][0], M.climate(t), M.tipping(p, "climate")])
        macros["DcOcc" + {0.4: "Low", 0.7: "Mid", 0.9: "High"}[occ]] = sig(t["ai_dc"][0])
    write_csv(csv_dir / "occupancy.csv",
              ["occupancy", "dc_kgCO2e", "total_kgCO2e", "gstar_climate"], csv_rows)

    # --- 5. one-at-a-time -----------------------------------------------
    oat = []
    for label, (field, low, high) in P.OAT_RANGES.items():
        res = []
        for v in (low, high):
            p = P.with_(**{field: v})
            res.append((M.gain(p, "climate"), M.tipping(p, "climate"),
                        M.gain(p, "primary"), M.tipping(p, "primary")))
        oat.append((label, res[0], res[1]))
    fixed = P.with_(pc_fab_follows_hours=False)
    oat.sort(key=lambda r: abs(r[2][0] - r[1][0]), reverse=True)
    write_csv(csv_dir / "one_at_a_time.csv",
              ["parameter", "gain_kg_first", "gstar_c_first", "gain_MJ_first", "gstar_e_first",
               "gain_kg_second", "gstar_c_second", "gain_MJ_second", "gstar_e_second"],
              [[l.replace("$_2$", "2"), *a, *c] for l, a, c in oat])
    rows = [[l, fr(a[0], signed=True), fr(c[0], signed=True), pct(a[1]), pct(c[1])]
            for l, a, c in oat]
    table(tex / "tab_oat.tex", "@{}lrrrr@{}",
          ["Paramètre (première valeur à seconde valeur)", r"\makecell[r]{Gain 1\\kg}",
           r"\makecell[r]{Gain 2\\kg}", r"$g^*$ 1", r"$g^*$ 2"], rows)

    # --- 6. improvements -------------------------------------------------
    measures = {
        "A. Sobriété des appels": M.sober_ai_table(b, P.SOBER_SHORT_MODEL, P.SOBER_TOKEN_CUT),
        "B. PC gardés 7 ans": M.impacts(P.with_(pc_lifetime_years=P.LONG_LIFETIME_YEARS), "with_ai"),
    }
    lean = P.with_(pc_lifetime_years=P.LONG_LIFETIME_YEARS)
    both = M.sober_ai_table(lean, P.SOBER_SHORT_MODEL, P.SOBER_TOKEN_CUT)
    measures["A + B"] = both
    rows = [["Avant (référence avec IA)", fr(tot["ai_c"]), "--", fr(tot["ai_e"], 1), "--"]]
    csv_rows = [["before", tot["ai_c"], 0, tot["ai_e"], 0]]
    for name, t in measures.items():
        c, e = M.climate(t), M.primary(t)
        rows.append([name, fr(c), fr(c - tot["ai_c"], signed=True), fr(e, 1), fr(e - tot["ai_e"], 1, signed=True)])
        csv_rows.append([name, c, c - tot["ai_c"], e, e - tot["ai_e"]])
        key = {"A. Sobriété des appels": "A", "B. PC gardés 7 ans": "B", "A + B": "AB"}[name]
        macros[f"Meas{key}C"] = fr(tot["ai_c"] - c)
        macros[f"Meas{key}E"] = fr(tot["ai_e"] - e, 1)
        macros[f"Meas{key}Pct"] = pct((tot["ai_c"] - c) / tot["ai_c"])
    table(tex / "tab_improve.tex", "@{}lrrrr@{}",
          ["Scénario", r"kgCO$_2$e", r"$\Delta$ kgCO$_2$e", "MJ", r"$\Delta$ MJ"], rows)
    write_csv(csv_dir / "improvements.csv",
              ["scenario", "kgCO2e", "delta_kgCO2e", "MJ_subtotal", "delta_MJ"], csv_rows)
    lean_na = M.impacts(lean, "no_ai")
    macros["MeasBNoAiC"] = fr(tot["na_c"] - M.climate(lean_na))
    macros["MeasBNoAiE"] = fr(tot["na_e"] - M.primary(lean_na), 1)

    # --- 7. numbers quoted in the text ----------------------------------
    ai_c, ai_e = M.climate(ai, M.AI_ITEMS), M.primary(ai, M.AI_ITEMS)
    gc_gain, ge_gain = tot["na_c"] - tot["ai_c"], tot["na_e"] - tot["ai_e"]
    hw_h = (M.inference_gpu_h(b, M.inference_kwh(b, b.with_ai)) + M.training_gpu_h(b, b.with_ai))
    share = M.dc_share(b, M.inference_kwh(b, b.with_ai) + M.training_kwh(b, b.with_ai))
    macros.update({
        "NaC": fr(tot["na_c"]), "AiC": fr(tot["ai_c"]), "NaE": fr(tot["na_e"], 1),
        "AiE": fr(tot["ai_e"], 1), "GainC": fr(gc_gain), "GainE": fr(ge_gain, 1),
        "GainCPct": pct(gc_gain / tot["na_c"]), "GainEPct": pct(ge_gain / tot["na_e"]),
        "GstarC": pct(gstar_c), "GstarE": pct(gstar_e),
        "AiOnlyC": fr(ai_c), "AiOnlyE": fr(ai_e, 1), "AiOnlyCPct": pct(ai_c / tot["ai_c"]),
        "PcShareC": pct(M.climate(na, M.PC_ITEMS) / tot["na_c"]),
        "PcFabShareC": pct(na["pc_fab"][0] / tot["na_c"]),
        "TrainC": c_fmt(ai["ai_training"][0]), "HwC": c_fmt(ai["ai_gpu"][0] + ai["ai_host"][0]),
        "GpuC": sig(ai["ai_gpu"][0]), "HostC": sig(ai["ai_host"][0]),
        "DcC": sig(ai["ai_dc"][0]), "InfC": c_fmt(ai["ai_inference"][0]),
        "TrainShareAI": pct(ai["ai_training"][0] / ai_c, 0),
        "Tokens": fr(M.project_tokens(b, b.with_ai), 0),
        "InfKwh": fr(M.inference_kwh(b, b.with_ai), 4),
        "TrainKwh": fr(M.training_kwh(b, b.with_ai), 4),
        "TrainGpuH": fr(M.training_gpu_h(b, b.with_ai), 1),
        "InfGpuH": fr(M.inference_gpu_h(b, M.inference_kwh(b, b.with_ai))),
        "HwGpuH": fr(hw_h), "ItKwh": fr(share * b.dc_it_kw * b.dc_life_years * 8760 * b.dc_occupancy, 3),
        "PerPointC": fr((M.climate(M.impacts(b, "with_ai", 0.0)) - M.climate(M.impacts(b, "with_ai", 0.01)))),
        "PerPointE": fr((M.primary(M.impacts(b, "with_ai", 0.0)) - M.primary(M.impacts(b, "with_ai", 0.01))), 1),
    })

    # threshold for the undocumented primary energy of AI hardware / building
    macros["MissGpuThreshold"] = fr(ge_gain / (hw_h * (1 + b.host_hw_share)), 0)
    macros["MissDcThreshold"] = fr(ge_gain / share / 1e9, 0)
    macros["HundredGpu"] = fr(3721 / (3 * 8760), 2)

    # fixed laptop allocation (time freed does not avoid manufacturing)
    fna, fai = M.impacts(fixed, "no_ai"), M.impacts(fixed, "with_ai")
    macros["FixedNaC"] = fr(M.climate(fna)); macros["FixedAiC"] = fr(M.climate(fai))
    macros["FixedNaE"] = fr(M.primary(fna), 1); macros["FixedAiE"] = fr(M.primary(fai), 1)
    macros["FixedGainC"] = fr(M.climate(fna) - M.climate(fai), signed=True)
    macros["FixedGstarC"] = pct(M.tipping(fixed, "climate"))
    macros["FixedGstarE"] = pct(M.tipping(fixed, "primary"))

    # published climate factors instead of the teaching fallbacks
    pub = P.with_(ef_pc=0.04144, ef_remote=0.3844)
    macros["PubNaC"] = fr(M.climate(M.impacts(pub, "no_ai")))
    macros["PubAiC"] = fr(M.climate(M.impacts(pub, "with_ai")))
    macros["PubGstarC"] = pct(M.tipping(pub, "climate"))

    # worst combination: 10 billion tokens
    worst = P.with_(lifetime_tokens=1e10)
    macros["TenBnGain"] = fr(M.gain(worst, "climate"), signed=True)
    macros["TenBnGstar"] = pct(M.tipping(worst, "climate"))

    (tex / "macros.tex").write_text(
        "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in macros.items()), encoding="utf-8")

    figures(fig_dir, na, ai, tot, compared, oat)
    print(f"no AI : {tot['na_c']:.3f} kgCO2e, {tot['na_e']:.1f} MJ")
    print(f"AI    : {tot['ai_c']:.3f} kgCO2e, {tot['ai_e']:.1f} MJ (subtotal)")
    print(f"tipping point g*: climate {gstar_c:.2%}, primary (provisional) {gstar_e:.2%}")


def figures(out, na, ai, tot, compared, oat):
    # stacked totals
    groups = [("Fabrication des PC", ("pc_fab",), NAVY), ("Usage des PC", ("pc_use",), DEEP),
              ("Réseau, recherche, documentation", M.WEB_ITEMS, LIGHT), ("IA", M.AI_ITEMS, PALE)]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.1))
    for ax, k, unit, title in ((axes[0], 0, "kgCO$_2$e", "Climat"),
                               (axes[1], 1, "MJ", "Énergie primaire (sous-total)")):
        bottom = [0, 0]
        for name, items, colour in groups:
            vals = [sum(t[i][k] or 0 for i in items) for t in (na, ai)]
            ax.bar(["Sans IA", "Avec IA"], vals, bottom=bottom, color=colour, width=.55, label=name)
            bottom = [x + y for x, y in zip(bottom, vals)]
        for x, v in enumerate(bottom):
            ax.text(x, v * 1.02, comma(v, 1), ha="center", color="#222222")
        ax.set_ylabel(unit); ax.set_title(title, color=NAVY); ax.set_ylim(0, max(bottom) * 1.14)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center", ncol=4,
               bbox_to_anchor=(.5, -.07), fontsize=9)
    fig.tight_layout()
    save(fig, out, "fig_totals")

    # totals at the g values of the assignment, against the no-AI line
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0))
    for ax, ind, ref, unit, digits in (
            (axes[0], M.climate, tot["na_c"], "kgCO$_2$e", 1),
            (axes[1], M.primary, tot["na_e"], "MJ (sous-total)", 0)):
        vals = [ind(M.impacts(P.BASE, "with_ai", g)) for g in P.G_VALUES]
        xs = range(len(vals))
        ax.bar(xs, vals, width=.62, color=[DEEP if v > ref else LIGHT for v in vals])
        for x, v in zip(xs, vals):
            ax.text(x, v * .06, comma(v, digits), ha="center", fontsize=9, color="white")
        ax.axhline(ref, color=NAVY, lw=1.2, ls="-.")
        ax.set_xticks(list(xs), [f"{100 * g:+.0f} %" if g else "0 %" for g in P.G_VALUES])
        ax.set_xlabel("gain de temps $g$"); ax.set_ylabel(unit)
        ax.set_ylim(0, max(vals) * 1.12)
    fig.legend(handles=[Patch(color=DEEP, label="IA défavorable"),
                        Patch(color=LIGHT, label="IA favorable"),
                        Line2D([], [], color=NAVY, ls="-.", label="référence sans IA")],
               loc="lower center", ncol=3, bbox_to_anchor=(.5, -.07), fontsize=9)
    fig.tight_layout()
    save(fig, out, "fig_g")

    # model comparison: what AI adds, and the tipping point
    rows = sorted(compared, key=lambda r: r[1], reverse=True)
    names = [r[0] + (" (réf.)" if r[0] == P.REFERENCE_MODEL else "") for r in rows]
    ys = range(len(rows))
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.8), sharey=True,
                             gridspec_kw={"width_ratios": (1.5, 1)})
    inf = [r[2] for r in rows]
    other = [r[1] - r[2] for r in rows]
    axes[0].barh(ys, inf, color=DEEP, height=.6, label="inférence")
    axes[0].barh(ys, other, left=inf, color=PALE, height=.6,
                 label="entraînement, matériel, bâtiment")
    for y, r in zip(ys, rows):
        axes[0].text(r[1] + .05, y, comma(r[1], 2), va="center", fontsize=9)
    axes[0].set_yticks(list(ys), names)
    axes[0].set_xlim(0, max(r[1] for r in rows) * 1.18)
    axes[0].set_xlabel("ajout de l'IA (kgCO$_2$e)")
    axes[0].xaxis.set_major_formatter(lambda x, _: comma(x, 1))
    pcts = [100 * r[3] for r in rows]
    axes[1].hlines(ys, 0, pcts, color=LIGHT, lw=1.5)
    axes[1].plot(pcts, ys, "o", color=DEEP, ms=6)
    for y, v in zip(ys, pcts):
        axes[1].text(v + .6, y, comma(v, 1) + " %", va="center", fontsize=9)
    axes[1].set_xlim(0, max(pcts) * 1.35)
    axes[1].set_xlabel("point de basculement $g^*$ (%)")
    axes[0].invert_yaxis()
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center", ncol=2,
               bbox_to_anchor=(.5, -.09), fontsize=9)
    fig.tight_layout()
    save(fig, out, "fig_models")

    # tornado on the climate gain
    base = tot["na_c"] - tot["ai_c"]
    top = oat[:8][::-1]
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    for y, (label, a, c) in enumerate(top):
        ax.barh(y, a[0] - base, left=base, color=LIGHT, height=.6)
        ax.barh(y, c[0] - base, left=base, color=DEEP, height=.6)
    ax.set_yticks(range(len(top)), [r[0] for r in top], fontsize=9)
    ax.axvline(base, color=GREY, lw=1); ax.axvline(0, color=NAVY, lw=1.2, ls="-.")
    ax.set_xlabel("gain climatique de l'IA à $g$ = 25 % (kgCO$_2$e ; négatif : IA défavorable)")
    ax.legend(handles=[Patch(color=LIGHT, label="première valeur"),
                       Patch(color=DEEP, label="seconde valeur")], fontsize=9, loc="lower right")
    save(fig, out, "fig_tornado")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "outputs")
    main(ap.parse_args().out)
