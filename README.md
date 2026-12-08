# QGIS Fieldbook

QGIS Fieldbook is a static learning website for beginners learning QGIS. It provides browser-readable books, downloadable DOCX and EPUB editions, sample GeoPackage data, and PowerPoint slide guides covering QGIS setup and common mapping workflows.

Downloadable DOCX, EPUB, and PowerPoint files are published as [GitHub Release assets](https://github.com/vibhuk23/QGIS-host/releases/latest). Git LFS copies are kept in the repository for source and preview generation.

## Available learning resources

- **QGIS Guide Book for Beginners**: a complete workflow from basemaps and vector layers to points, lines, polygons, and maps of India and Punjab.
- **QGIS Handbook for Beginners**: a visual companion covering the introductory QGIS workflow.
- **Slide guides**: step-by-step PowerPoint presentations for tasks such as downloading QGIS, adding basemaps, adding layers, marking points, and creating lines and polygons.
- **Example data**: GeoPackage files and a QGIS data archive for practice.

## Browse the site

Open `index.html` directly in a browser, or serve the repository with any static HTTP server:

```powershell
python -m http.server 8000
```

Then visit `http://localhost:8000`.

## Repository layout

```text
index.html                  Main QGIS Fieldbook website
downloads/                  Git LFS copies of the DOCX and EPUB books
previews/                   Browser-readable generated book pages and images
qgis/                       Source DOCX files and numbered PowerPoint guides (Git LFS)
tools/                      Python tools used to generate browser previews
QGIS.gpkg                   Example GeoPackage data
final.gpkg                  Final sample GeoPackage data
QGIS.7z                     QGIS project/data archive
QGIS_Handbook_Kindle.7z     Kindle handbook archive
```

## Regenerate the browser editions

The preview pages are generated from the source DOCX files with the Python standard library:

```powershell
python tools/build_book_previews.py
```

This updates:

- `previews/qgis-guide.html`
- `previews/qgis-handbook.html`
- the extracted image assets in `previews/assets/`

No third-party Python packages are required.
