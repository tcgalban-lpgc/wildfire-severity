from pathlib import Path
from pystac_client import Client
from urllib.request import urlretrieve

url_stac = "https://earth-search.aws.element84.com/v1"
catalogo = Client.open(url_stac)

DESTINO_BASE = Path(r"C:\Users\tcgal\OneDrive\Documents\tejeda-incendio-sentinel2\imagenes_tejeda")
punto_tejeda = {"type": "Point", "coordinates": [-15.615, 27.995]}

busqueda = catalogo.search(
    collections=["sentinel-2-l2a"],
    intersects=punto_tejeda,
    datetime="2023-06-15/2023-08-30",
    query={"eo:cloud_cover": {"lt": 10}},
)

items = sorted(busqueda.items(), key=lambda x: x.datetime)
print(f"Se encontraron {len(items)} escenas Sentinel-2:\n")
for item in items:
    print(f"Fecha: {item.datetime.strftime('%Y-%m-%d')} | Nubes: {item.properties.get('eo:cloud_cover', 0):.2f}% | ID: {item.id}")

# Separar escenas PRE-incendio (antes del 24 de julio) y POST-incendio (después del 1 de agosto)
pre_items = [i for i in items if i.datetime.strftime("%Y-%m-%d") < "2023-07-24"]
post_items = [i for i in items if i.datetime.strftime("%Y-%m-%d") > "2023-08-01"]

if pre_items and post_items:
    # Elegir la escena con menos nubes de cada periodo
    escena_pre = min(pre_items, key=lambda x: x.properties.get("eo:cloud_cover", 100))
    escena_post = min(post_items, key=lambda x: x.properties.get("eo:cloud_cover", 100))

    for etiqueta, escena in [("PRE_incendio", escena_pre), ("POST_incendio", escena_post)]:
        fecha = escena.datetime.strftime("%Y-%m-%d")
        carpeta = DESTINO_BASE / f"{etiqueta}_{fecha}"
        carpeta.mkdir(parents=True, exist_ok=True)
        print(f"\nDescargando {etiqueta} ({fecha} - ID: {escena.id})...")

        # Bandas necesarias para NDVI (red, nir) y NBR de severidad de incendios (nir, swir22)
        for banda in ("red", "nir", "swir22"):
            asset = escena.assets.get(banda)
            if asset:
                destino = carpeta / f"{banda}.tif"
                if not destino.exists():  # Evita volver a descargar si ya existe
                    urlretrieve(asset.href, destino)
                print(f"  -> Guardada {banda}.tif")
else:
    print("Faltan escenas limpias en alguno de los dos periodos.")
