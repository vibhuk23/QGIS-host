import html
import posixpath
import re
import zipfile
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parent.parent
PREVIEWS = ROOT / "previews"
NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "v": "urn:schemas-microsoft-com:vml",
}
W = "{" + NS["w"] + "}"
R = "{" + NS["r"] + "}"


def escape(value):
    return html.escape(value or "", quote=True)


def prop(node, path):
    found = node.find(path, NS) if node is not None else None
    return found.get(W + "val") if found is not None else None


def image_markup(node, relationships, asset_names, slug):
    blip = node.find(".//a:blip", NS)
    vml_image = node.find(".//v:imagedata", NS)
    rel_id = (
        (blip.get(R + "embed") or blip.get(R + "link"))
        if blip is not None
        else vml_image.get(R + "id") if vml_image is not None else None
    )
    if not rel_id or rel_id not in relationships:
        return ""
    name = posixpath.basename(relationships[rel_id])
    if name not in asset_names:
        return ""

    doc_properties = node.find(".//wp:docPr", NS)
    alt = (
        (doc_properties.get("descr") or doc_properties.get("title"))
        if doc_properties is not None
        else None
    ) or "Illustration from the QGIS book"
    extent = node.find(".//wp:extent", NS)
    width = ""
    if extent is not None:
        try:
            pixels = round(int(extent.get("cx")) / 9525)
            if pixels > 0:
                width = f' width="{pixels}"'
        except (TypeError, ValueError):
            pass

    src = f"assets/{slug}/{quote(name)}"
    return (
        f'<figure class="book-figure"><img src="{src}" alt="{escape(alt)}" '
        f'loading="lazy" decoding="async"{width}></figure>'
    )


def render_run(run, relationships, asset_names, slug):
    pieces = []
    for child in run:
        if child.tag == W + "rPr":
            continue
        if child.tag == W + "t":
            pieces.append(escape(child.text))
        elif child.tag == W + "tab":
            pieces.append('<span aria-hidden="true">&emsp;</span>')
        elif child.tag in (W + "br", W + "cr"):
            pieces.append("<br>")
        elif child.tag in (W + "drawing", W + "pict"):
            pieces.append(image_markup(child, relationships, asset_names, slug))

    content = "".join(pieces)
    properties = run.find("w:rPr", NS)
    if properties is not None:
        bold = properties.find("w:b", NS)
        if bold is not None and bold.get(W + "val") not in ("0", "false", "off"):
            content = f"<strong>{content}</strong>"
        if properties.find("w:i", NS) is not None:
            content = f"<em>{content}</em>"
        if properties.find("w:u", NS) is not None:
            content = f"<u>{content}</u>"
    return content


def render_inline(node, relationships, asset_names, slug):
    pieces = []
    for child in node:
        if child.tag == W + "r":
            pieces.append(render_run(child, relationships, asset_names, slug))
        elif child.tag in (W + "hyperlink", W + "smartTag"):
            pieces.append(render_inline(child, relationships, asset_names, slug))
        elif child.tag == W + "sdt":
            content = child.find("w:sdtContent", NS)
            if content is not None:
                pieces.append(render_inline(content, relationships, asset_names, slug))
        elif child.tag in (W + "drawing", W + "pict"):
            pieces.append(image_markup(child, relationships, asset_names, slug))
    return "".join(pieces)


def render_paragraph(paragraph, relationships, asset_names, slug, number_formats):
    content = render_inline(paragraph, relationships, asset_names, slug)
    if not content.strip():
        return None, None

    properties = paragraph.find("w:pPr", NS)
    style = prop(properties, "w:pStyle")
    tag = "p"
    if style and re.fullmatch(r"Heading[1-9]", style):
        tag = f"h{min(int(style[7:]) + 1, 6)}"
    alignment = prop(properties, "w:jc")
    alignment = {"center": "center", "right": "right", "both": "justify"}.get(
        alignment
    )
    style_attr = f' style="text-align:{alignment}"' if alignment else ""

    number_properties = properties.find("w:numPr", NS) if properties is not None else None
    if number_properties is not None:
        number_id = prop(number_properties, "w:numId")
        return f"<li>{content}</li>", number_formats.get(number_id, "decimal")
    return f"<{tag}{style_attr}>{content}</{tag}>", None


def render_table(table, relationships, asset_names, slug, number_formats):
    rows = table.findall("w:tr", NS)
    if not rows:
        return ""
    column_count = max(len(row.findall("w:tc", NS)) for row in rows)
    if column_count == 1:
        rendered_rows = []
        for row in rows:
            cell = row.find("w:tc", NS)
            content = render_blocks(
                list(cell), relationships, asset_names, slug, number_formats
            )
            rendered_rows.append(f'<div class="book-row">{content}</div>')
        return '<section class="book-block">' + "".join(rendered_rows) + "</section>"

    result = ['<div class="table-scroll"><table><tbody>']
    for row in rows:
        result.append("<tr>")
        for cell in row.findall("w:tc", NS):
            span = prop(cell.find("w:tcPr", NS), "w:gridSpan")
            colspan = f' colspan="{span}"' if span and span != "1" else ""
            content = render_blocks(
                list(cell), relationships, asset_names, slug, number_formats
            )
            result.append(f"<td{colspan}>{content}</td>")
        result.append("</tr>")
    result.append("</tbody></table></div>")
    return "".join(result)


def render_blocks(nodes, relationships, asset_names, slug, number_formats):
    rendered = []
    open_list = None
    for node in nodes:
        markup = None
        list_format = None
        if node.tag == W + "p":
            markup, list_format = render_paragraph(
                node, relationships, asset_names, slug, number_formats
            )
        elif node.tag == W + "tbl":
            markup = render_table(
                node, relationships, asset_names, slug, number_formats
            )

        if list_format != open_list:
            if open_list:
                rendered.append(f"</{open_list}>")
                open_list = None
            if list_format:
                open_list = "ul" if list_format in ("bullet", "none") else "ol"
                rendered.append(f"<{open_list}>")
        if markup:
            rendered.append(markup)
    if open_list:
        rendered.append(f"</{open_list}>")
    return "".join(rendered)


CSS = """
:root{color-scheme:light;--ink:#1b302c;--muted:#62726c;--paper:#f6f5ee;--card:#fffefa;--green:#21483d;--green-dark:#122b27;--line:#dfe5d9;--lime:#d3ef83}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.7 "Segoe UI",Arial,sans-serif}.top{position:sticky;top:0;z-index:2;background:#f6f5eeed;border-bottom:1px solid var(--line);backdrop-filter:blur(10px)}.top-inner{width:min(1040px,calc(100% - 32px));min-height:62px;margin:auto;display:flex;align-items:center;justify-content:space-between;gap:12px}.top a{color:var(--green);font-weight:700;text-decoration:none}.top .download{border:1px solid var(--line);border-radius:8px;padding:8px 12px}.reader{width:min(900px,calc(100% - 32px));margin:28px auto 80px}.intro{padding:30px clamp(22px,6vw,58px);border-radius:18px;background:var(--green-dark);color:#fffefa}.intro p{margin:0;color:#d4dfd6}.intro .kicker{color:var(--lime);font-size:.76rem;font-weight:800;letter-spacing:.13em;text-transform:uppercase}.intro h1{margin:6px 0 12px;font:500 clamp(2rem,5vw,3.4rem)/1.08 Georgia,serif;letter-spacing:-.03em}.hint{margin:18px 0 28px;color:var(--muted);font-size:.9rem}.book-content{padding:clamp(20px,5vw,52px);border:1px solid var(--line);border-radius:14px;background:var(--card);box-shadow:0 12px 40px #162e270c;overflow-wrap:anywhere}.book-content h2,.book-content h3,.book-content h4,.book-content h5,.book-content h6{color:var(--green-dark);line-height:1.25}.book-content h2{margin:2em 0 .6em;font:500 clamp(1.55rem,4vw,2.1rem)/1.2 Georgia,serif}.book-content h3{margin:1.7em 0 .5em;font-size:1.25rem}.book-content h4,.book-content h5,.book-content h6{margin:1.3em 0 .45em}.book-content p{margin:.5em 0 1em}.book-content ul,.book-content ol{padding-left:1.5em}.book-content li{padding-left:.2em;margin:.4em 0}.book-block{margin:1em 0;padding:16px;border:1px solid var(--line);border-radius:10px;background:#fff}.book-row+.book-row{margin-top:12px;padding-top:12px;border-top:1px solid var(--line)}.book-figure{margin:14px 0;text-align:center}.book-figure img{display:block;width:auto;height:auto;max-width:100%;max-height:82vh;margin:auto;object-fit:contain;border-radius:4px}.table-scroll{margin:1.2em 0;overflow-x:auto;border:1px solid var(--line);border-radius:8px}.book-content table{width:100%;border-collapse:collapse;background:#fff}.book-content td{min-width:100px;padding:10px 12px;border:1px solid var(--line);vertical-align:top}.book-content tr:first-child td{background:#edf0e5;font-weight:700}.book-content td p:first-child{margin-top:0}.book-content td p:last-child{margin-bottom:0}.book-content u{text-underline-offset:2px}:focus-visible{outline:3px solid #e48a58;outline-offset:3px}@media(max-width:600px){.reader{margin-top:16px}.top-inner{min-height:56px}.book-block{padding:12px}.book-content{padding:18px}}
"""


def get_number_formats(archive):
    if "word/numbering.xml" not in archive.namelist():
        return {}
    root = ET.fromstring(archive.read("word/numbering.xml"))
    abstract_formats = {}
    for abstract in root.findall("w:abstractNum", NS):
        abstract_id = prop(abstract, "w:abstractNumId")
        formats = abstract.findall("w:lvl/w:numFmt", NS)
        abstract_formats[abstract_id] = (
            formats[0].get(W + "val") if formats else "decimal"
        )
    formats = {}
    for number in root.findall("w:num", NS):
        number_id = prop(number, "w:numId")
        abstract_id = prop(number, "w:abstractNumId")
        if number_id and abstract_id:
            formats[number_id] = abstract_formats.get(abstract_id, "decimal")
    return formats


def build_preview(source, slug, title, description, docx_href, epub_href):
    with zipfile.ZipFile(ROOT / source) as archive:
        document = ET.fromstring(archive.read("word/document.xml"))
        relation_root = ET.fromstring(
            archive.read("word/_rels/document.xml.rels")
        )
        relationships = {}
        for relation in relation_root:
            if relation.get("TargetMode") != "External":
                relationships[relation.get("Id")] = posixpath.normpath(
                    posixpath.join("word", relation.get("Target", ""))
                )

        asset_directory = PREVIEWS / "assets" / slug
        asset_directory.mkdir(parents=True, exist_ok=True)
        asset_names = set()
        for name in archive.namelist():
            if name.startswith("word/media/") and not name.endswith("/"):
                basename = posixpath.basename(name)
                (asset_directory / basename).write_bytes(archive.read(name))
                asset_names.add(basename)

        body = document.find("w:body", NS)
        content = render_blocks(
            list(body), relationships, asset_names, slug, get_number_formats(archive)
        )
        image_references = len(body.findall(".//a:blip", NS)) + len(
            body.findall(".//v:imagedata", NS)
        )
        if not content or not image_references:
            raise RuntimeError(f"No rendered content or images found in {source}")

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="description" content="{escape(description)}"><meta name="theme-color" content="#122b27"><title>{escape(title)} · QGIS Fieldbook</title>
<style>{CSS}</style>
</head>
<body>
<header class="top"><div class="top-inner"><a href="../index.html">← QGIS Fieldbook</a><a class="download" href="{docx_href}" download>Download DOCX</a></div></header>
<main class="reader"><section class="intro"><p class="kicker">Browser edition · QGIS Fieldbook</p><h1>{escape(title)}</h1><p>{escape(description)}</p></section><p class="hint">This reading page is generated from the book document and includes its embedded illustrations. Use your browser's find command to search the text. <a href="{epub_href}" download>Download EPUB</a> for e-readers.</p><article class="book-content">{content}</article></main>
</body>
</html>"""
    (PREVIEWS / f"{slug}.html").write_text(page, encoding="utf-8")
    print(
        f"{slug}: {image_references} image references, {len(asset_names)} image files, "
        f"{len(content):,} HTML characters"
    )


if __name__ == "__main__":
    build_preview(
        Path("qgis") / "QGIS_Guide_Book.docx",
        "qgis-guide",
        "QGIS Guide Book for Beginners",
        "From zero to points, lines, polygons, and maps of India and Punjab.",
        "../downloads/QGIS_Guide_Book.docx",
        "../downloads/QGIS_Guide_Book_Kindle.epub",
    )
    build_preview(
        Path("qgis") / "QGIS_Handbook.docx",
        "qgis-handbook",
        "QGIS Handbook for Beginners",
        "A visual, step-by-step companion for learning QGIS, from the first basemap to points, lines, polygons, and maps.",
        "../downloads/QGIS_Handbook.docx",
        "../downloads/QGIS_Handbook_Kindle.epub",
    )
