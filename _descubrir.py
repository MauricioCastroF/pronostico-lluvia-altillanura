# -*- coding: utf-8 -*-
"""Temporal: identifica los IDs validos de modelo en la API de Open-Meteo."""
import json, urllib.parse, urllib.request, urllib.error

FC  = "https://api.open-meteo.com/v1/forecast"
ENS = "https://ensemble-api.open-meteo.com/v1/ensemble"

DET = {
 "ECMWF IFS 9km": ["ecmwf_ifs","ecmwf_ifs_hres","ecmwf_ifs009"],
 "ECMWF IFS 0.25": ["ecmwf_ifs025"],
 "ECMWF AIFS": ["ecmwf_aifs025_single","ecmwf_aifs025"],
 "GFS": ["gfs_seamless","gfs_global","gfs025","gfs013","ncep_gfs025","gfs_global_025"],
 "ICON": ["icon_seamless","icon_global","dwd_icon","dwd_icon_global","dwd_icon_seamless"],
 "GEM": ["gem_seamless","gem_global","cmc_gem_gdps","gem_gdps","cmc_gem_global"],
 "ARPEGE": ["meteofrance_arpege_world","meteofrance_arpege_world025",
            "meteofrance_seamless","arpege_world","arpege_seamless"],
 "UKMO": ["ukmo_global_deterministic_10km","ukmo_seamless"],
 "JMA": ["jma_gsm","jma_seamless"],
 "CMA": ["cma_grapes_global"],
}
EN = {
 "ENS ECMWF IFS": ["ecmwf_ifs025"],
 "ENS ECMWF AIFS": ["ecmwf_aifs025_single","ecmwf_aifs025"],
 "ENS GEFS": ["gfs025","gfs05","gfs_seamless","gefs025","gefs05",
              "ncep_gefs025","gfs_seamless_eps","ncep_gefs05"],
 "ENS ICON": ["dwd_icon_seamless_eps","dwd_icon_global_eps","dwd_icon_eps",
              "icon_seamless","icon_global","icon_global_eps"],
 "ENS GEM": ["gem_global","cmc_gem_geps","gem_geps","gem_global_eps","gem_seamless"],
}

def probar(base, mid):
    q = urllib.parse.urlencode({"latitude":4.09,"longitude":-72.96,
        "daily":"precipitation_sum","models":mid,"forecast_days":1,
        "timezone":"America/Bogota"})
    try:
        with urllib.request.urlopen(f"{base}?{q}", timeout=30) as r:
            js = json.loads(r.read().decode())
        d = (js[0] if isinstance(js, list) else js).get("daily", {})
        v = d.get("precipitation_sum")
        return ("OK  valor=%s" % v) if v else "VACIO"
    except urllib.error.HTTPError as e:
        return "HTTP %s  %s" % (e.code, e.read().decode()[:90].replace("\n"," "))
    except Exception as e:
        return "ERR %s" % e

print("===== DETERMINISTICOS =====")
for et, cands in DET.items():
    for m in cands:
        print("  %-16s %-34s %s" % (et, m, probar(FC, m)))
print("===== ENSEMBLES =====")
for et, cands in EN.items():
    for m in cands:
        print("  %-16s %-34s %s" % (et, m, probar(ENS, m)))
