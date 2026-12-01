import os
from pathlib import Path

# Configurar antes de importar GeoPandas o Rasterio.
os.environ["GDAL_DATA"] = (
    r"C:\Users\tcgal\miniconda3\envs\gis_env\Library\share\gdal"
)

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from matplotlib.colors import BoundaryNorm, ListedColormap
from rasterio.features import shapes
from shapely.geometry import shape


# Rutas relativas a la carpeta donde está este script.
CARPETA_PROYECTO = Path(__file__).resolve().parent
CARPETA_RESULTADOS = CARPETA_PROYECTO / "resultados"
CARPETA_RESULTADOS.mkdir(parents=True, exist_ok=True)

RUTA_DNBR = CARPETA_PROYECTO / "resultados_severidad" / "dNBR.tif"
RUTA_GEOJSON = CARPETA_RESULTADOS / "perimetro_tejeda_2023.geojson"
RUTA_MAPA = CARPETA_RESULTADOS / "mapa_final_tejeda_github.png"

UMBRAL_CAMBIO = 0.10
AREA_MINIMA_HA = 1.0

print(f"Leyendo archivo dNBR: {RUTA_DNBR}")

if not RUTA_DNBR.is_file():
    raise FileNotFoundError(f"No se encontró el ráster: {RUTA_DNBR}")

# Leer dNBR y obtener geometría de referencia.
with rasterio.open(RUTA_DNBR) as src:
    if src.crs is None:
        raise ValueError("El ráster dNBR no tiene CRS definido.")

    dnbr_mascara = src.read(1, masked=True).astype(np.float32)
    dnbr = dnbr_mascara.filled(np.nan)

    crs_img = src.crs
    transform_img = src.transform
    extent = [
        src.bounds.left,
        src.bounds.right,
        src.bounds.bottom,
        src.bounds.top,
    ]

# Vectorizar solo píxeles válidos con dNBR >= umbral.
mascara_quemada = (
    np.isfinite(dnbr)
    & (dnbr >= UMBRAL_CAMBIO)
)

if not np.any(mascara_quemada):
    raise ValueError(
        f"No hay píxeles válidos con dNBR >= {UMBRAL_CAMBIO:.2f}."
    )

poligonos = [
    shape(geometria)
    for geometria, valor in shapes(
        mascara_quemada.astype(np.uint8),
        mask=mascara_quemada,
        transform=transform_img,
    )
    if valor == 1
]

if not poligonos:
    raise ValueError("No se pudieron generar polígonos desde el ráster.")

gdf_perimetro = gpd.GeoDataFrame(
    {"geometry": poligonos},
    crs=crs_img,
)

# Calcular área en hectáreas y eliminar polígonos pequeños aislados.
gdf_utm = gdf_perimetro.to_crs("EPSG:32628")
gdf_utm["area_ha"] = gdf_utm.geometry.area / 10_000

gdf_filtrado = gdf_utm.loc[
    gdf_utm["area_ha"] >= AREA_MINIMA_HA
].copy()

if gdf_filtrado.empty:
    raise ValueError(
        f"No quedaron polígonos de al menos {AREA_MINIMA_HA} ha. "
        "Reduce AREA_MINIMA_HA o revisa el umbral de dNBR."
    )

# Disolver los fragmentos que superan el tamaño mínimo.
perimetro_principal = gdf_filtrado[["geometry"]].dissolve()

# Calcular el área total del perímetro vectorizado.
area_estimada_ha = perimetro_principal.geometry.area.sum() / 10_000

# Guardar el perímetro en WGS84.
perimetro_principal.to_crs("EPSG:4326").to_file(
    RUTA_GEOJSON,
    driver="GeoJSON",
)

print(f"Perímetro vectorizado guardado: {RUTA_GEOJSON}")
print(f"Superficie estimada: {area_estimada_ha:.1f} ha")
print(
    "Es un perímetro espectral calculado con dNBR, "
    "no el perímetro oficial del incendio."
)

# Preparar el dNBR para mostrar solo valores por encima del umbral.
dnbr_enmascarado = np.where(
    mascara_quemada,
    dnbr,
    np.nan,
)

# Clases: baja, moderada-baja, moderada-alta y alta.
colores = [
    "#ffffbf",
    "#fdae61",
    "#f46d43",
    "#d7191c",
]
cmap_sev = ListedColormap(colores)

limites = [0.10, 0.27, 0.44, 0.66, 2.0]
norm = BoundaryNorm(limites, cmap_sev.N)

fig, ax = plt.subplots(figsize=(10, 7))

imagen = ax.imshow(
    dnbr_enmascarado,
    cmap=cmap_sev,
    norm=norm,
    extent=extent,
    origin="upper",
)

perimetro_principal.boundary.plot(
    ax=ax,
    color="#222222",
    linewidth=0.8,
)

barra = plt.colorbar(
    imagen,
    ax=ax,
    ticks=[0.185, 0.355, 0.55, 1.0],
    shrink=0.65,
)
barra.ax.set_yticklabels(
    [
        "Severidad baja",
        "Moderada-baja",
        "Moderada-alta",
        "Severidad alta",
    ]
)
barra.set_label("dNBR")

ax.set_title(
    "Cambio espectral del incendio de Gran Canaria (julio de 2023)\n"
    "Sentinel-2 L2A: 09/07/2023 vs. 08/08/2023",
    fontsize=13,
    fontweight="bold",
)
ax.set_axis_off()

plt.tight_layout()
plt.savefig(RUTA_MAPA, dpi=300, bbox_inches="tight")
print(f"Mapa guardado: {RUTA_MAPA}")

plt.show()