# Wildfire Burn Severity & Spectral Perimeter Mapping: Gran Canaria (July 2023)

Remote sensing and geospatial analysis project assessing the burn severity and spectral perimeter of the July 2023 forest fire in the summit of **Gran Canaria** (originating in **Tejeda** and spreading across **Vega de San Mateo**, **Valsequillo**, and **San Bartolomé de Tirajana**) using multispectral **Sentinel-2 L2A** imagery, Python geospatial libraries, and QGIS.

![Burn Severity Map Gran Canaria July 2023](mapa_resultados_severidad_incendio.png)

## Methodology & Workflow
1. **Automated STAC Discovery (`pystac-client`):** Queried the Element 84 Earth Search STAC API to retrieve cloud-free (<10%) Sentinel-2 Level-2A scenes immediately before (**July 9, 2023**) and after (**August 8, 2023**) the wildfire event.
2. **Spectral Index Computation (`rasterio`, `numpy`):**
   * Aligned Near-Infrared (**NIR - Band 8**, 10 m) and Short-Wave Infrared (**SWIR2 - Band 12**, 20 m) bands to a unified 10 m UTM 28N (`EPSG:32628`) grid. Selected `NIR` and `SWIR2` over `NDVI` (`RED`) due to their superior sensitivity to vegetation moisture loss and char/ash in dry summer Mediterranean/Macaronesian ecosystems.
   * Computed the **Normalized Burn Ratio (NBR)** for both dates and derived the **Differenced NBR ($\text{dNBR} = \text{NBR}_{\text{pre}} - \text{NBR}_{\text{post}}$)**.
3. **Severity Classification, Vectorization & Cartography (`geopandas`, `shapely`, `QGIS`):**
   * Classified burn severity following standard USGS / EFFIS thresholds (`Low`, `Moderate-Low`, `Moderate-High`, `High`).
   * Vectorized the spectrally affected footprint ($\text{dNBR} \ge 0.10$, filtering isolated noise < 1 ha) into a GeoJSON layer (`perimetro_tejeda_2023.geojson`) and produced the final cartographic layout in **QGIS** over high-resolution orthophotography and IGN municipal boundaries.

## Key Results & Official Validation
* **Estimated Spectral Burned Area ($\text{dNBR} \ge 0.10$):** **353.4 hectares**.
* **Validation against Official Assessment:** The spatial footprint closely matches the official severity map published by the Environmental Service of **Cabildo de Gran Canaria** (**431 ha** total operational perimeter; 113 ha high severity, 163 ha moderate, 154 ha low/unburned):
  **[Official Report & Map – Cabildo de Gran Canaria (Aug 1, 2023)](https://cabildo.grancanaria.com/w/solo-113-de-las-431-hect%C3%A1reas-del-incendio-de-tejeda-presentan-afecci%C3%B3n-de-alta-intensidad)**
* **Methodological Note:** Whereas the Cabildo's operational assessment applies the Relative Differenced NBR (**RdNBR**, Miller & Thode, 2007) within a field-delineated fire perimeter (431 ha), this automated optical pipeline uses standard **dNBR** thresholding ($\ge 0.10$), capturing ~82% of the total area while excluding unburned interior patches and low-intensity surface burns beneath intact Canary Island pine (*Pinus canariensis*) canopies.

## Tech Stack
* **Python:** `pystac-client`, `rasterio`, `geopandas`, `shapely`, `numpy`
* **GIS & Cartography:** `QGIS`, IGN Administrative Boundaries (`EPSG:32628`), IDECanarias Orthophotography.
* **Data Sources:** Copernicus Sentinel-2 L2A (AWS Open Data / Earth Search STAC).

## Repository Structure
* `buscar_sentinel.py`: STAC catalog query and automated download of pre/post-fire Sentinel-2 bands.
* `calcular_severidad_tejeda.py`: Band alignment, `NBR`/`dNBR` computation, and USGS severity classification (`GeoTIFF`).
* `vectorizar_perimetro.py`: Raster-to-vector polygon extraction (`GeoJSON`).
* `resultados/mapa_final_tejeda_github.png`: Final cartographic layout produced in **QGIS**.
* `resultados/perimetro_tejeda_2023.geojson`: Interactive vector footprint viewable directly on GitHub.
