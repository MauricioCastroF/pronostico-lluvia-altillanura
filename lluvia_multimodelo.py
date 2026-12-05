#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pronostico multimodelo de lluvia diaria - Zona de influencia Agricola De Los Llanos
Replica la tabla comparativa de modelos usando la API de Open-Meteo.

Uso:
    python3 lluvia_multimodelo.py                 # zona completa (promedio de puntos)
    python3 lluvia_multimodelo.py --demo          # render de prueba sin red
    python3 lluvia_multimodelo.py --descubrir     # valida identificadores de modelo
"""
import argparse, json, os, sys, time
from datetime import datetime, timezone, timedelta
import urllib.request, urllib.parse, urllib.error

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.colorbar import ColorbarBase

# ----------------------------------------------------------------------------
# CONFIGURACION  -- EDITAR AQUI
# ----------------------------------------------------------------------------
# Puntos de muestreo de la zona de influencia. Reemplazar por centroides reales
# de finca / nucleo (exportables desde PostGIS: ST_Centroid por UID_FINCA).
PUNTOS = [
    ("Planta / Pto. Lopez",  4.0900, -72.9600),
    ("Nucleo Norte",         4.2200, -72.8000),
    ("Nucleo Centro",        4.1000, -72.7000),
    ("Nucleo Sur",           3.9500, -72.8500),
    ("Nucleo Oriente",       4.1500, -72.5500),
]
ZONA = "Zona de influencia ALL - Altillanura, Meta"
TZ = "America/Bogota"
DIAS = 5

# Identificadores candidatos: se prueba en orden y se usa el primero que responda
MODELOS_DET = [
    ("ECMWF IFS 9km",   ["ecmwf_ifs"]),
    ("ECMWF IFS 0.25°", ["ecmwf_ifs025"]),
    ("ECMWF AIFS",      ["ecmwf_aifs025_single"]),
    ("GFS",             ["gfs013", "gfs_seamless", "gfs_global"]),
    ("ICON",            ["dwd_icon", "icon_global"]),
    ("GEM",             ["cmc_gem_gdps", "gem_global"]),
    ("ARPEGE",          ["meteofrance_arpege_world025", "meteofrance_arpege_world"]),
    ("UKMO",            ["ukmo_global_deterministic_10km"]),
    ("JMA",             ["jma_gsm"]),
    ("CMA",             ["cma_grapes_global"]),
]
# Directorio de meta.json por modelo: NO coincide con el id de la API.
META_DIRS = {
    "ECMWF IFS 9km":   ["ecmwf_ifs"],
    "ECMWF IFS 0.25°": ["ecmwf_ifs025"],
    "ECMWF AIFS":      ["ecmwf_aifs025_single", "ecmwf_aifs025"],
    "GFS":             ["ncep_gfs013", "ncep_gfs025", "gfs013", "gfs025"],
    "ICON":            ["dwd_icon", "icon"],
    "GEM":             ["cmc_gem_gdps", "gem_gdps"],
    "ARPEGE":          ["meteofrance_arpege_world025", "meteofrance_arpege_world"],
    "UKMO":            ["ukmo_global_deterministic_10km"],
    "JMA":             ["jma_gsm"],
    "CMA":             ["cma_grapes_global"],
    "ENS ECMWF IFS":   ["ecmwf_ifs025"],
    "ENS ECMWF AIFS":  ["ecmwf_aifs025_single", "ecmwf_aifs025"],
    "ENS GEFS":        ["ncep_gefs025", "ncep_gefs05"],
    "ENS ICON":        ["dwd_icon_eps", "dwd_icon_global_eps", "dwd_icon"],
    "ENS GEM":         ["cmc_gem_geps", "gem_geps"],
}

MODELOS_ENS = [
    ("ENS ECMWF IFS",   ["ecmwf_ifs025"]),
    ("ENS ECMWF AIFS",  ["ecmwf_aifs025_single"]),
    ("ENS GEFS",        ["ncep_gefs025", "gfs025", "gfs05"]),
    ("ENS ICON",        ["dwd_icon_global_eps", "dwd_icon_seamless_eps"]),
    ("ENS GEM",         ["cmc_gem_geps", "gem_global"]),
]

URL_FC  = "https://api.open-meteo.com/v1/forecast"
URL_ENS = "https://ensemble-api.open-meteo.com/v1/ensemble"
URL_META = "https://api.open-meteo.com/data/{m}/static/meta.json"

# Escala de color identica a la referencia
BINS   = [0, 1, 5, 10, 15, 20, 30, 40, 50, 75, 100]
COLORS = ["#ffffff", "#e3f0fb", "#c6e0f5", "#8ec6ee", "#5aa9e6",
          "#2e86d9", "#1267bf", "#7a3fb5", "#a333a3", "#c92a6e"]
CMAP = ListedColormap(COLORS); CMAP.set_over("#7d0b3a")
NORM = BoundaryNorm(BINS, CMAP.N)

# ----------------------------------------------------------------------------
def _get(url, params, timeout=30, reintentos=3):
    q = urllib.parse.urlencode(params, doseq=True)
    for i in range(reintentos):
        try:
            with urllib.request.urlopen(f"{url}?{q}", timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return {"error": True, "reason": e.read().decode()[:200]}
            time.sleep(1.5 * (i + 1))
        except Exception:
            time.sleep(1.5 * (i + 1))
    return {"error": True, "reason": "timeout"}


def es_error(js):
    """La API devuelve una lista cuando se consultan varias coordenadas."""
    return isinstance(js, dict) and bool(js.get("error"))


def rodada(etiqueta, model_id):
    """Hora de inicializacion de la ultima corrida (meta.json).

    El directorio de meta.json no coincide con el id de la API, asi que se
    prueban varios candidatos. Devolver None significa "hora desconocida",
    NO "modelo desactualizado": los datos se conservan igual.
    """
    for mid in META_DIRS.get(etiqueta, []) + [model_id]:
        try:
            with urllib.request.urlopen(URL_META.format(m=mid), timeout=20) as r:
                meta = json.loads(r.read().decode())
            t = meta.get("last_run_initialisation_time")
            if t is not None:
                return datetime.fromtimestamp(int(t), tz=timezone.utc)
        except Exception:
            continue
    return None


def fechas_objetivo():
    hoy = datetime.now(timezone(timedelta(hours=-5))).date()
    return [hoy + timedelta(days=i) for i in range(DIAS)]


# ----------------------------------------------------------------------------
def traer_deterministicos(puntos):
    lats = [p[1] for p in puntos]; lons = [p[2] for p in puntos]
    salida = {}
    for etiqueta, candidatos in MODELOS_DET:
        ok = None
        for mid in candidatos:
            js = _get(URL_FC, {
                "latitude": lats, "longitude": lons,
                "daily": "precipitation_sum", "models": mid,
                "forecast_days": DIAS, "timezone": TZ,
            })
            if not es_error(js):
                ok = (mid, js); break
        if ok is None:
            salida[etiqueta] = {"id": candidatos[0], "serie": None, "rodada": None}
            continue
        mid, js = ok
        bloques = js if isinstance(js, list) else [js]
        mat = []
        for b in bloques:
            v = b.get("daily", {}).get("precipitation_sum")
            if v: mat.append([np.nan if x is None else float(x) for x in v[:DIAS]])
        serie = np.nanmean(np.array(mat), axis=0) if mat else None
        salida[etiqueta] = {"id": mid, "serie": serie,
                            "puntos": np.array(mat) if mat else None,
                            "rodada": rodada(etiqueta, mid)}
    return salida


def traer_ensembles(puntos):
    lats = [p[1] for p in puntos]; lons = [p[2] for p in puntos]
    salida = {}
    for etiqueta, candidatos in MODELOS_ENS:
        ok = None
        for mid in candidatos:
            js = _get(URL_ENS, {
                "latitude": lats, "longitude": lons,
                "daily": "precipitation_sum", "models": mid,
                "forecast_days": DIAS, "timezone": TZ,
            })
            if not es_error(js):
                ok = (mid, js); break
        if ok is None:
            salida[etiqueta] = {"id": candidatos[0], "media": None,
                                "p10": None, "p90": None, "rodada": None}
            continue
        mid, js = ok
        bloques = js if isinstance(js, list) else [js]
        miembros = []                      # (n_miembros*n_puntos, DIAS)
        for b in bloques:
            d = b.get("daily", {})
            for k, v in d.items():
                if not k.startswith("precipitation_sum"):
                    continue
                miembros.append([np.nan if x is None else float(x) for x in v[:DIAS]])
        if not miembros:
            salida[etiqueta] = {"id": mid, "media": None, "p10": None,
                                "p90": None, "rodada": None}
            continue
        M = np.array(miembros)
        salida[etiqueta] = {
            "id": mid,
            "media": np.nanmean(M, axis=0),
            "p10":   np.nanpercentile(M, 10, axis=0),
            "p90":   np.nanpercentile(M, 90, axis=0),
            "rodada": rodada(etiqueta, mid),
        }
    return salida


# ----------------------------------------------------------------------------
def _txt_color(v):
    return "white" if (v is not None and not np.isnan(v) and v >= 20) else "#111111"


def render(det, ens, fechas, titulo, subtitulo, salida, consulta_utc, descartar_viejas=True):
    filas_det = [e for e, _ in MODELOS_DET]
    filas_ens = [e for e, _ in MODELOS_ENS]
    n = len(filas_det) + len(filas_ens) + 1

    fig_h = 1.30 + 0.46 * n + 1.35
    fig, ax = plt.subplots(figsize=(13.6, fig_h))
    ax.set_axis_off()

    x_mod, x_run, x_d0, x_tot = 0.0, 0.200, 0.312, 0.885
    w_day = (x_tot - x_d0) / DIAS
    w_totc = 0.115
    y_top = 1.0
    h = 1.0 / (n + 1.6)

    def celda(x, y, w, hh, val, bold=False, italic=False, sub=None, gris=False):
        if val is None or (isinstance(val, float) and np.isnan(val)):
            ax.add_patch(plt.Rectangle((x, y - hh), w, hh, facecolor="#e6e6e6",
                                       edgecolor="white", lw=1.2))
            ax.text(x + w / 2, y - hh / 2, "—", ha="center", va="center",
                    fontsize=12, color="#666666")
            return
        fc = "#f0f0f0" if gris else CMAP(NORM(val))
        tc = "#111111" if gris else _txt_color(val)
        ax.add_patch(plt.Rectangle((x, y - hh), w, hh, facecolor=fc,
                                   edgecolor="white", lw=1.2))
        dy = 0.12 * hh if sub else 0
        ax.text(x + w / 2, y - hh / 2 + dy, f"{val:.1f}", ha="center", va="center",
                fontsize=12.5, fontweight="bold" if bold else "normal",
                style="italic" if italic else "normal", color=tc)
        if sub:
            ax.text(x + w / 2, y - hh / 2 - 0.30 * hh, sub, ha="center", va="center",
                    fontsize=8.2, color=tc)

    # encabezado
    y = y_top
    ax.text(x_run + 0.056, y - h / 2, "Corrida (UTC)", ha="center", va="center",
            fontsize=9.8, fontweight="bold")
    for j, f in enumerate(fechas):
        dia = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"][f.weekday()]
        ax.text(x_d0 + w_day * (j + .5), y - h / 2, f"{dia} {f.day:02d}/{f.month:02d}",
                ha="center", va="center", fontsize=11.5, fontweight="bold")
    ax.text(x_tot + w_totc / 2, y - h / 2, "TOTAL (mm)", ha="center", va="center",
            fontsize=11.5, fontweight="bold")
    y -= h

    hoy_utc = datetime.now(timezone.utc).date()

    def fila(etiqueta, serie, run, italic=False, sub=None, bold=False, idx=0):
        nonlocal y
        ax.text(x_run - 0.012, y - h / 2, etiqueta, ha="right", va="center",
                fontsize=12.5, style="italic" if italic else "normal",
                fontweight="bold" if bold else "normal")
        # corrida
        if run is None:
            rtxt, viejo = "s/d", False   # hora desconocida: se conservan los datos
        else:
            rtxt = f"{run.day:02d}/{run.month:02d} {run.hour:02d}Z"
            viejo = (run.date() < hoy_utc - timedelta(days=1))
        ax.add_patch(plt.Rectangle((x_run, y - h), 0.112, h,
                                   facecolor="#f0f0f0" if idx % 2 == 0 else "#fafafa",
                                   edgecolor="white", lw=1.2))
        ax.text(x_run + 0.056, y - h / 2, rtxt, ha="center", va="center", fontsize=9.8)
        usar = serie if (serie is not None and not (viejo and descartar_viejas)) else None
        for j in range(DIAS):
            v = None if usar is None else usar[j]
            s = None
            if sub is not None and usar is not None:
                s = f"({sub[0][j]:.1f}–{sub[1][j]:.1f})"
            celda(x_d0 + w_day * j, y, w_day, h, v, bold=italic or bold,
                  italic=False, sub=s)
        tot = None if usar is None else float(np.nansum(usar))
        celda(x_tot, y, w_totc, h, tot, bold=True, gris=True)
        y -= h
        return usar

    series_todas = []
    for i, e in enumerate(filas_det):
        d = det.get(e, {})
        u = fila(e, d.get("serie"), d.get("rodada"), idx=i)
        if u is not None: series_todas.append(u)

    ax.plot([x_run, x_tot + w_totc], [y, y], color="black", lw=1.6)
    for i, e in enumerate(filas_ens):
        d = ens.get(e, {})
        sub = (d["p10"], d["p90"]) if d.get("p10") is not None else None
        u = fila(e, d.get("media"), d.get("rodada"), italic=True, sub=sub, idx=i)
        if u is not None: series_todas.append(u)

    ax.plot([x_run, x_tot + w_totc], [y, y], color="black", lw=1.6)
    media = np.nanmean(np.array(series_todas), axis=0) if series_todas else None
    ax.text(x_run - 0.012, y - h / 2, "MEDIA GENERAL", ha="right", va="center",
            fontsize=12.5, fontweight="bold")
    ax.add_patch(plt.Rectangle((x_run, y - h), 0.112, h, facecolor="#f0f0f0",
                               edgecolor="white", lw=1.2))
    ax.text(x_run + 0.056, y - h / 2, "-", ha="center", va="center", fontsize=9.8)
    for j in range(DIAS):
        celda(x_d0 + w_day * j, y, w_day, h,
              None if media is None else media[j], bold=True)
    celda(x_tot, y, w_totc, h,
          None if media is None else float(np.nansum(media)), bold=True, gris=True)
    y -= h

    # lineas verticales
    for xv in (x_run, x_d0, x_tot):
        ax.plot([xv, xv], [y_top, y], color="black", lw=1.6)

    ax.set_xlim(-0.265, 1.005); ax.set_ylim(y - 0.015, y_top + h * 0.15)
    ax.set_title(f"{titulo}\n{subtitulo}", fontsize=14.5, fontweight="bold", pad=10)

    # barra de color
    cax = fig.add_axes([0.22, 0.112, 0.60, 0.020])
    cb = ColorbarBase(cax, cmap=CMAP, norm=NORM, orientation="horizontal",
                      extend="max", ticks=BINS)
    cb.set_label("Lluvia diaria (mm)", fontsize=10.5, labelpad=2)
    cb.ax.tick_params(labelsize=9)

    fig.text(0.115, 0.042, "Cursiva = ensemble: media y (P10–P90)  |  Corrida en UTC  |  "
                           "— = sin corrida actualizada hoy (dato descartado)",
             fontsize=9.5)
    fig.text(0.115, 0.016, f"Consulta: {consulta_utc} UTC", fontsize=9.5)
    fig.text(0.885, 0.016, "Datos: Open-Meteo", fontsize=9.5, ha="right")

    fig.subplots_adjust(left=0.175, right=0.985, top=0.885, bottom=0.165)
    fig.savefig(salida, dpi=140, facecolor="white")
    plt.close(fig)
    return salida, media


def exportar_csv(det, ens, fechas, ruta):
    """Registro plano para contrastar despues contra pluviometro."""
    import csv as _csv
    consulta = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(ruta, "w", newline="", encoding="utf-8") as fh:
        w = _csv.writer(fh)
        w.writerow(["consulta_utc", "modelo", "tipo", "corrida_utc",
                    "fecha", "lluvia_mm", "p10_mm", "p90_mm"])
        for et, _ in MODELOS_DET:
            d = det.get(et, {})
            run = d.get("rodada")
            run = run.strftime("%Y-%m-%dT%H:%M:%SZ") if run else ""
            for j, f in enumerate(fechas):
                v = None if d.get("serie") is None else d["serie"][j]
                w.writerow([consulta, et, "deterministico", run, f.isoformat(),
                            "" if v is None else f"{v:.2f}", "", ""])
        for et, _ in MODELOS_ENS:
            d = ens.get(et, {})
            run = d.get("rodada")
            run = run.strftime("%Y-%m-%dT%H:%M:%SZ") if run else ""
            for j, f in enumerate(fechas):
                m = None if d.get("media") is None else d["media"][j]
                lo = None if d.get("p10") is None else d["p10"][j]
                hi = None if d.get("p90") is None else d["p90"][j]
                w.writerow([consulta, et, "ensemble", run, f.isoformat(),
                            "" if m is None else f"{m:.2f}",
                            "" if lo is None else f"{lo:.2f}",
                            "" if hi is None else f"{hi:.2f}"])
    return ruta


# ----------------------------------------------------------------------------
def demo():
    rng = np.random.default_rng(7)
    fechas = fechas_objetivo()
    ahora = datetime.now(timezone.utc)
    run = ahora.replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=1)
    det = {}
    for i, (e, c) in enumerate(MODELOS_DET):
        if e == "GEM":
            det[e] = {"id": c[0], "serie": None, "rodada": None}; continue
        det[e] = {"id": c[0], "serie": np.round(rng.gamma(1.1, 6, DIAS), 1),
                  "rodada": run}
    ens = {}
    for e, c in MODELOS_ENS:
        if e == "ENS ICON":
            ens[e] = {"id": c[0], "media": None, "p10": None, "p90": None,
                      "rodada": None}; continue
        m = np.round(rng.gamma(1.3, 5, DIAS), 1)
        ens[e] = {"id": c[0], "media": m, "p10": np.round(m * .25, 1),
                  "p90": np.round(m * 2.1, 1), "rodada": run}
    return render(det, ens, fechas,
                  f"Pronóstico de lluvia diaria por modelo — {ZONA}",
                  f"Promedio de {len(PUNTOS)} puntos  |  Próximos {DIAS} días  "
                  f"[DEMO — datos sintéticos]",
                  "demo_tabla.png", ahora.strftime("%d/%m/%Y %H:%M"))


def descubrir():
    print("Validando identificadores...\n")
    for et, cands in MODELOS_DET:
        for mid in cands:
            js = _get(URL_FC, {"latitude": 4.09, "longitude": -72.96,
                               "daily": "precipitation_sum", "models": mid,
                               "forecast_days": 1, "timezone": TZ})
            print(f"  {et:18s} {mid:36s} {'OK' if not es_error(js) else 'FALLA'}")
    for et, cands in MODELOS_ENS:
        for mid in cands:
            js = _get(URL_ENS, {"latitude": 4.09, "longitude": -72.96,
                                "daily": "precipitation_sum", "models": mid,
                                "forecast_days": 1, "timezone": TZ})
            print(f"  {et:18s} {mid:36s} {'OK' if not es_error(js) else 'FALLA'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--descubrir", action="store_true")
    ap.add_argument("--salida", default="pronostico_lluvia_ALL.png")
    ap.add_argument("--csv", default=None, help="ruta del CSV de registro")
    a = ap.parse_args()
    if a.descubrir:
        descubrir(); sys.exit(0)
    if a.demo:
        p, _ = demo(); print("OK ->", p); sys.exit(0)
    ahora = datetime.now(timezone.utc)
    det = traer_deterministicos(PUNTOS)
    ens = traer_ensembles(PUNTOS)
    p, media = render(det, ens, fechas_objetivo(),
                      f"Pronóstico de lluvia diaria por modelo — {ZONA}",
                      f"Promedio de {len(PUNTOS)} puntos  |  Próximos {DIAS} días",
                      a.salida, ahora.strftime("%d/%m/%Y %H:%M"))
    if a.csv:
        exportar_csv(det, ens, fechas_objetivo(), a.csv)
        print("CSV ->", a.csv)
    print("OK ->", p)
