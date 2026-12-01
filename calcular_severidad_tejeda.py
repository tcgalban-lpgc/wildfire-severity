import os
from pathlib import Path

# Configurar antes de importar GeoPandas y Rasterio.
os.environ["GDAL_DATA"] = (
    r"C:\Users\tcgal\miniconda3\envs\gis_env\Library\share\gdal"
)

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.warp import Resampling, reproject


# ---------------------------------------------------------------------
# Rutas y configuración
# ---------------------------------------------------------------------

CARPETA_PROYECTO = Path(__file__).resolve().parent

RUTA_AREA_ESTUDIO = CARPETA_PROYECTO / "area_estudio.shp"

DIR_PRE = (
    CARPETA_PROYECTO
    / "imagenes_tejeda"
    / "PRE_incendio_2023-07-09"
)
DIR_POST = (
    CARPETA_PROYECTO
    / "imagenes_tejeda"
    / "POST_incendio_2023-08-08"
)

ARCHIVO_NIR = "nir.tif"
ARCHIVO_SWIR = "swir22.tif"

RUTA_SALIDA = CARPETA_PROYECTO / "resultados_severidad"


def cargar_area_estudio():
    """Carga y valida el polígono de estudio."""
    if not RUTA_AREA_ESTUDIO.is_file():
        raise FileNotFoundError(
            f"No se encontró el shapefile: {RUTA_AREA_ESTUDIO}"
        )

    area = gpd.read_file(RUTA_AREA_ESTUDIO)

    if area.empty:
        raise ValueError("El shapefile del área de estudio está vacío.")

    if area.crs is None:
        raise ValueError(
            "area_estudio.shp no tiene CRS definido. "
            "Comprueba que esté presente su archivo .prj."
        )

    area = area.loc[
        area.geometry.notna() & ~area.geometry.is_empty
    ].copy()

    if area.empty:
        raise ValueError("El shapefile no contiene geometrías válidas.")

    # Combina las geometrías en un solo polígono.
    area = area.dissolve()

    # Calcula la superficie en UTM 28N, en hectáreas.
    area_utm = area.to_crs("EPSG:32628")
    superficie_ha = area_utm.geometry.area.sum() / 10_000

    print(f"Área de estudio: {RUTA_AREA_ESTUDIO}")
    print(f"CRS del área: {area.crs}")
    print(f"Superficie del área de estudio: {superficie_ha:.2f} ha")

    return area


def leer_recortar_banda(ruta, area, perfil_ref=None):
    """Lee una banda, la recorta al área y, si procede, la alinea."""
    ruta = Path(ruta)

    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el raster: {ruta}")

    if area.crs is None:
        raise ValueError("El área de estudio no tiene CRS definido.")

    with rasterio.open(ruta) as src:
        if src.crs is None:
            raise ValueError(f"El raster no tiene CRS definido: {ruta}")

        # Reproyecta el polígono al CRS del raster antes de recortar.
        area_raster = area.to_crs(src.crs)
        geometrias = [
            geometria.__geo_interface__
            for geometria in area_raster.geometry
            if geometria is not None and not geometria.is_empty
        ]

        try:
            recorte, transform_recorte = mask(
                src,
                geometrias,
                crop=True,
                filled=False,
            )
        except ValueError as exc:
            raise ValueError(
                f"El área de estudio no se solapa con el raster: {ruta}"
            ) from exc

        banda_enmascarada = recorte[0]
        banda = banda_enmascarada.astype(np.float32)

        # Los píxeles fuera del polígono o nodata quedan como NaN.
        mascara = np.ma.getmaskarray(banda_enmascarada)
        banda[mascara] = np.nan

        crs_recorte = src.crs

        perfil = src.profile.copy()
        perfil.update(
            height=banda.shape[0],
            width=banda.shape[1],
            transform=transform_recorte,
            dtype="float32",
            nodata=np.nan,
            count=1,
        )

    if perfil_ref is None:
        return banda, perfil

    # Alinea la banda con la cuadrícula de referencia, definida por NIR PRE.
    banda_alineada = np.full(
        (perfil_ref["height"], perfil_ref["width"]),
        np.nan,
        dtype=np.float32,
    )

    reproject(
        source=banda,
        destination=banda_alineada,
        src_transform=transform_recorte,
        src_crs=crs_recorte,
        src_nodata=np.nan,
        dst_transform=perfil_ref["transform"],
        dst_crs=perfil_ref["crs"],
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )

    return banda_alineada, perfil_ref


def calcular_nbr(nir, swir):
    """Calcula NBR y deja como NaN los píxeles sin datos."""
    denominador = nir + swir
    nbr = np.full(nir.shape, np.nan, dtype=np.float32)

    validos = (
        np.isfinite(nir)
        & np.isfinite(swir)
        & (denominador != 0)
    )

    nbr[validos] = (
        (nir[validos] - swir[validos])
        / denominador[validos]
    )

    return nbr


def guardar_geotiff(ruta, datos, perfil_ref):
    """Guarda una matriz como GeoTIFF."""
    perfil = perfil_ref.copy()
    perfil.update(
        driver="GTiff",
        height=datos.shape[0],
        width=datos.shape[1],
        count=1,
        dtype="float32",
        nodata=np.nan,
        compress="lzw",
    )

    with rasterio.open(ruta, "w", **perfil) as destino:
        destino.write(datos.astype(np.float32), 1)


def imprimir_estadisticas(dnbr, perfil_ref):
    """Imprime estadísticas y superficie por rangos exploratorios."""
    valores = dnbr[np.isfinite(dnbr)]

    if valores.size == 0:
        raise ValueError("El dNBR no contiene píxeles válidos.")

    print("\nEstadísticas de dNBR dentro del área de estudio:")
    print(f"Píxeles válidos: {valores.size:,}")
    print(f"Mínimo:          {np.min(valores):.4f}")
    print(f"Máximo:          {np.max(valores):.4f}")
    print(f"Media:           {np.mean(valores):.4f}")
    print(f"Mediana:         {np.median(valores):.4f}")
    print(f"Percentil 5:     {np.percentile(valores, 5):.4f}")
    print(f"Percentil 95:    {np.percentile(valores, 95):.4f}")

    # Área del píxel en hectáreas. El ráster de referencia debe estar
    # en un CRS proyectado con unidades en metros.
    transformacion = perfil_ref["transform"]
    pixel_area_m2 = abs(transformacion.a * transformacion.e)
    pixel_area_ha = pixel_area_m2 / 10_000

    # Rangos exploratorios de dNBR, en unidades decimales.
    clases = [
        ("Descenso fuerte (< -0.25)", -np.inf, -0.25),
        ("Descenso leve (-0.25 a -0.10)", -0.25, -0.10),
        ("Cambio bajo (-0.10 a 0.10)", -0.10, 0.10),
        ("Cambio moderado (0.10 a 0.27)", 0.10, 0.27),
        ("Cambio alto (0.27 a 0.44)", 0.27, 0.44),
        ("Cambio muy alto (>= 0.44)", 0.44, np.inf),
    ]

    print("\nSuperficie por rangos exploratorios:")
    for nombre, limite_inferior, limite_superior in clases:
        dentro_de_clase = (
            (valores >= limite_inferior)
            & (valores < limite_superior)
        )
        cantidad = np.count_nonzero(dentro_de_clase)
        superficie_ha = cantidad * pixel_area_ha
        porcentaje = 100 * cantidad / valores.size

        print(
            f"{nombre}: {superficie_ha:.2f} ha "
            f"({porcentaje:.1f}%)"
        )

def reclasificar_dnbr(dnbr, perfil_ref):
    """
    Clasifica dNBR con umbrales de referencia.
    Escribe 0 como NoData y las clases como valores 1 a 7.
    """
    clases = np.zeros(dnbr.shape, dtype=np.uint8)
    validos = np.isfinite(dnbr)

    # Valores negativos: posible reverdecimiento posterior.
    clases[validos & (dnbr < -0.25)] = 1
    clases[validos & (dnbr >= -0.25) & (dnbr < -0.10)] = 2

    # Sin cambio claro y severidad creciente.
    clases[validos & (dnbr >= -0.10) & (dnbr < 0.10)] = 3
    clases[validos & (dnbr >= 0.10) & (dnbr < 0.27)] = 4
    clases[validos & (dnbr >= 0.27) & (dnbr < 0.44)] = 5
    clases[validos & (dnbr >= 0.44) & (dnbr < 0.66)] = 6
    clases[validos & (dnbr >= 0.66)] = 7

    ruta_clasificado = RUTA_SALIDA / "dNBR_clasificado.tif"

    perfil = perfil_ref.copy()
    perfil.update(
        driver="GTiff",
        count=1,
        dtype="uint8",
        nodata=0,
        compress="lzw",
    )

    with rasterio.open(ruta_clasificado, "w", **perfil) as dst:
        dst.write(clases, 1)

    nombres = {
        1: "Reverdecimiento alto",
        2: "Reverdecimiento bajo",
        3: "Sin cambio / no quemado",
        4: "Severidad baja",
        5: "Severidad moderada-baja",
        6: "Severidad moderada-alta",
        7: "Severidad alta",
    }

    transformacion = perfil_ref["transform"]
    area_pixel_ha = abs(transformacion.a * transformacion.e) / 10_000
    total_validos = np.count_nonzero(validos)

    print("\nSuperficie por clase de dNBR:")
    for valor, nombre in nombres.items():
        cantidad = np.count_nonzero(clases == valor)
        superficie_ha = cantidad * area_pixel_ha
        porcentaje = (
            100 * cantidad / total_validos if total_validos else 0
        )
        print(
            f"{valor} — {nombre}: "
            f"{superficie_ha:.2f} ha ({porcentaje:.1f}%)"
        )

    print(f"\nRáster clasificado guardado en: {ruta_clasificado}")

def main():
    area = cargar_area_estudio()
    RUTA_SALIDA.mkdir(parents=True, exist_ok=True)

    print(f"\nCarpeta PRE: {DIR_PRE}")
    print(f"Carpeta POST: {DIR_POST}")

    # NIR PRE establece la cuadrícula de referencia.
    nir_pre, perfil_ref = leer_recortar_banda(
        DIR_PRE / ARCHIVO_NIR,
        area,
    )

    swir_pre, _ = leer_recortar_banda(
        DIR_PRE / ARCHIVO_SWIR,
        area,
        perfil_ref=perfil_ref,
    )

    nir_post, _ = leer_recortar_banda(
        DIR_POST / ARCHIVO_NIR,
        area,
        perfil_ref=perfil_ref,
    )

    swir_post, _ = leer_recortar_banda(
        DIR_POST / ARCHIVO_SWIR,
        area,
        perfil_ref=perfil_ref,
    )

    nbr_pre = calcular_nbr(nir_pre, swir_pre)
    nbr_post = calcular_nbr(nir_post, swir_post)
    dnbr = nbr_pre - nbr_post

    guardar_geotiff(
        RUTA_SALIDA / "NBR_pre.tif",
        nbr_pre,
        perfil_ref,
    )
    guardar_geotiff(
        RUTA_SALIDA / "NBR_post.tif",
        nbr_post,
        perfil_ref,
    )
    guardar_geotiff(
        RUTA_SALIDA / "dNBR.tif",
        dnbr,
        perfil_ref,
    )

    reclasificar_dnbr(dnbr, perfil_ref)

    imprimir_estadisticas(dnbr, perfil_ref)

    print(f"\nResultados guardados en: {RUTA_SALIDA}")
    print("Archivos creados: NBR_pre.tif, NBR_post.tif y dNBR.tif")


if __name__ == "__main__":
    main()