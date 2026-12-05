# Pronóstico multimodelo de lluvia — Altillanura (Meta, Colombia)

Tabla comparativa de **lluvia diaria** para la zona de influencia del ingenio,
bajo ~10 modelos globales determinísticos (ECMWF IFS 9 km, ECMWF IFS 0.25°,
ECMWF AIFS, GFS, ICON, GEM, ARPEGE, UKMO, JMA, CMA) y 5 ensembles con media y
rango P10–P90. Datos de la API abierta de [Open-Meteo](https://open-meteo.com)
(sin token).

Se regenera **sola, todos los días a las 05:27 (hora de Bogotá)** mediante
GitHub Actions.

## Salidas

| Archivo | Contenido |
|---|---|
| `pronostico_lluvia_ALL.png` | Tabla del día (siempre la más reciente) |
| `historico/AAAA-MM-DD.png` | Copia fechada de cada corrida |
| `historico/AAAA-MM-DD.csv` | Registro plano: modelo, corrida, fecha, mm, P10, P90 |
| `index.html` | Página de GitHub Pages con la tabla del día |

El CSV existe para lo que motivó el ejercicio: contrastar después qué modelo se
acerca más al dato real de los pluviómetros.

## Configuración

Los puntos de muestreo se editan en `PUNTOS`, al inicio de `lluvia_multimodelo.py`:

```python
PUNTOS = [
    ("Planta / Pto. Lopez",  4.0900, -72.9600),
    ...
]
```

Reemplazar por los centroides reales de finca (exportables desde PostGIS con
`ST_Centroid` por `UID_FINCA`). La tabla promedia todos los puntos.

## Ejecución local

```bash
pip install -r requirements.txt
python lluvia_multimodelo.py --salida tabla.png --csv registro.csv
python lluvia_multimodelo.py --demo        # maqueta sin red
python lluvia_multimodelo.py --descubrir   # valida identificadores de modelo
```

## Notas

- Los identificadores exactos de cada modelo no están documentados públicamente;
  el script prueba candidatos y descarta el que falle, igual que hace con una
  corrida desactualizada.
- GitHub desactiva los `cron` de repositorios sin actividad durante 60 días.
  Un commit o una ejecución manual reinicia el contador.
