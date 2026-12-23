from __future__ import annotations

import io
from datetime import datetime
from typing import Any

import barcode
from barcode.writer import ImageWriter, SVGWriter
from reportlab.graphics import renderSVG
from reportlab.graphics.barcode import code128, qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas


def generate_barcode_svg(code: str) -> bytes:
    """Render a crisp SVG Code 128 barcode."""
    buf = io.BytesIO()
    code_obj = barcode.get("code128", code, writer=SVGWriter())
    code_obj.write(
        buf,
        options={
            "module_width": 0.32,
            "module_height": 14.0,
            "quiet_zone": 3.5,
            "font_size": 10,
            "text_distance": 4.0,
            "background": "white",
            "foreground": "black",
        },
    )
    return buf.getvalue()


def generate_barcode_png(code: str) -> bytes:
    """Render a high-DPI PNG Code 128 barcode."""
    buf = io.BytesIO()
    code_obj = barcode.get("code128", code, writer=ImageWriter())
    code_obj.write(
        buf,
        options={
            "module_width": 0.35,
            "module_height": 15.0,
            "quiet_zone": 4.0,
            "font_size": 11,
            "text_distance": 4.5,
            "dpi": 300,
            "background": "white",
            "foreground": "black",
        },
    )
    return buf.getvalue()


def generate_qr_svg(data: str, size: int = 180) -> bytes:
    """Generate a clean standalone SVG QR code for quick mobile LAN access."""
    qr_widget = qr.QrCodeWidget(data)
    bounds = qr_widget.getBounds()
    w = bounds[2] - bounds[0]
    h = bounds[3] - bounds[1]
    d = Drawing(size, size, transform=[size / w, 0, 0, size / h, 0, 0])
    d.add(qr_widget)
    svg_str = renderSVG.drawToString(d)
    return svg_str.encode("utf-8")


def _truncate_text(text: str, font_name: str, font_size: float, max_width: float) -> str:
    if stringWidth(text, font_name, font_size) <= max_width:
        return text
    ellipsis = "..."
    result = text
    while result and stringWidth(result + ellipsis, font_name, font_size) > max_width:
        result = result[:-1]
    return (result.rstrip() + ellipsis) if result else ellipsis


def _wrap_two_lines(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if stringWidth(trial, font_name, font_size) <= max_width:
            current = trial
        else:
            if not lines:
                if current:
                    lines.append(current)
                    current = word
                else:
                    lines.append(_truncate_text(word, font_name, font_size, max_width))
                    current = ""
            else:
                remaining = f"{current} {word}".strip()
                lines.append(_truncate_text(remaining, font_name, font_size, max_width))
                return lines[:2]
    if current:
        if len(lines) == 0:
            lines.append(_truncate_text(current, font_name, font_size, max_width))
        else:
            lines.append(_truncate_text(current, font_name, font_size, max_width))
    return lines[:2]


LAYOUTS: dict[str, dict[str, Any]] = {
    "standard": {
        "cols": 3,
        "rows": 7,
        "gap_x": 3.5 * mm,
        "gap_y": 3.0 * mm,
        "title_size": 8.5,
        "meta_size": 6.8,
        "code_size": 8.0,
        "bar_height": 13.5 * mm,
    },
    "large": {
        "cols": 2,
        "rows": 5,
        "gap_x": 5.0 * mm,
        "gap_y": 4.0 * mm,
        "title_size": 10.5,
        "meta_size": 8.0,
        "code_size": 9.5,
        "bar_height": 19.0 * mm,
    },
    "compact": {
        "cols": 3,
        "rows": 9,
        "gap_x": 3.0 * mm,
        "gap_y": 2.2 * mm,
        "title_size": 7.5,
        "meta_size": 6.2,
        "code_size": 7.2,
        "bar_height": 10.5 * mm,
    },
}


def generate_labels_pdf(
    items: list[dict[str, Any]],
    layout: str = "standard",
    copies: int = 1,
) -> bytes:
    """
    Generate an A4 printable PDF with sharp vector Code 128 barcodes for warehouse shelves.
    """
    cfg = LAYOUTS.get(layout, LAYOUTS["standard"])
    copies = max(1, min(int(copies), 20))

    expanded: list[dict[str, Any]] = []
    for item in items:
        for _ in range(copies):
            expanded.append(item)

    buf = io.BytesIO()
    page_w, page_h = A4
    margin_x = 10 * mm
    margin_top = 17 * mm
    margin_bottom = 12 * mm

    cols: int = cfg["cols"]
    rows: int = cfg["rows"]
    gap_x: float = cfg["gap_x"]
    gap_y: float = cfg["gap_y"]

    usable_w = page_w - 2 * margin_x
    usable_h = page_h - margin_top - margin_bottom
    cell_w = (usable_w - (cols - 1) * gap_x) / cols
    cell_h = (usable_h - (rows - 1) * gap_y) / rows

    per_page = cols * rows
    total_pages = max(1, (len(expanded) + per_page - 1) // per_page)
    generated_at = datetime.now().strftime("%d/%m/%Y %H:%M")

    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle("Etiquetas de Código de Barras - Artemísia Papelaria Alternativa")

    brand_pink = colors.HexColor("#fe4885")
    brand_soft_pink = colors.HexColor("#ffb6bb")
    brand_black = colors.HexColor("#000000")
    brand_muted = colors.HexColor("#52525b")

    def draw_header_footer(page_num: int) -> None:
        c.saveState()
        # Faixa superior rosa choque
        c.setFillColor(brand_pink)
        c.rect(margin_x, page_h - 6.8 * mm, page_w - 2 * margin_x, 1.8 * mm, stroke=0, fill=1)

        c.setFont("Helvetica-Bold", 10.5)
        c.setFillColor(brand_black)
        c.drawString(margin_x, page_h - 11.5 * mm, "Artemísia Papelaria Alternativa — Etiquetas de Almoxarifado")

        c.setFont("Helvetica", 8)
        c.setFillColor(brand_muted)
        c.drawRightString(
            page_w - margin_x,
            page_h - 11.5 * mm,
            f"Gerado em {generated_at} • {len(items)} item(ns) • {len(expanded)} etiqueta(s)",
        )

        c.setStrokeColor(brand_soft_pink)
        c.setLineWidth(0.8)
        c.line(margin_x, page_h - 13.8 * mm, page_w - margin_x, page_h - 13.8 * mm)

        c.setFont("Helvetica", 7.5)
        c.setFillColor(brand_muted)
        c.drawString(margin_x, 6.5 * mm, "Recorte nas linhas tracejadas e cole na prateleira ou embalagem do material.")
        c.drawRightString(page_w - margin_x, 6.5 * mm, f"Página {page_num} de {total_pages}")
        c.restoreState()

    if not expanded:
        draw_header_footer(1)
        c.setFont("Helvetica", 12)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawCentredString(page_w / 2, page_h / 2, "Nenhum item cadastrado para gerar etiquetas.")
        c.save()
        return buf.getvalue()

    for page_idx in range(total_pages):
        if page_idx > 0:
            c.showPage()
        draw_header_footer(page_idx + 1)

        page_items = expanded[page_idx * per_page : (page_idx + 1) * per_page]
        for idx, item in enumerate(page_items):
            row_i = idx // cols
            col_i = idx % cols

            x = margin_x + col_i * (cell_w + gap_x)
            y = page_h - margin_top - (row_i + 1) * cell_h - row_i * gap_y

            # Label border (soft pink dashed cut guide) + top hot-pink accent stripe
            c.saveState()
            c.setStrokeColor(brand_soft_pink)
            c.setLineWidth(0.75)
            c.setDash(3, 2)
            c.roundRect(x, y, cell_w, cell_h, 2.2 * mm, stroke=1, fill=0)
            c.setDash()
            c.setFillColor(brand_pink)
            c.rect(x + 2.4 * mm, y + cell_h - 1.1 * mm, cell_w - 4.8 * mm, 1.1 * mm, stroke=0, fill=1)
            c.restoreState()

            pad_x = 3.0 * mm
            inner_w = cell_w - 2 * pad_x

            # Item Name (1 or 2 lines near top)
            title_size = cfg["title_size"]
            name_lines = _wrap_two_lines(str(item.get("name", "")), "Helvetica-Bold", title_size, inner_w)

            c.setFillColor(colors.HexColor("#0f172a"))
            c.setFont("Helvetica-Bold", title_size)
            text_top = y + cell_h - 4.2 * mm
            for line_i, line in enumerate(name_lines):
                c.drawString(x + pad_x, text_top - line_i * (title_size * 1.18), line)

            # Meta line (location + category + unit)
            meta_parts = []
            loc = str(item.get("location", "")).strip()
            cat = str(item.get("category", "")).strip()
            unit = str(item.get("unit", "")).strip()
            if loc:
                meta_parts.append(f"Local: {loc}")
            if cat:
                meta_parts.append(cat)
            if unit:
                meta_parts.append(f"({unit})")
            meta_text = " • ".join(meta_parts)

            meta_size = cfg["meta_size"]
            meta_y = text_top - len(name_lines) * (title_size * 1.18) - 0.6 * mm
            if meta_text:
                c.setFont("Helvetica", meta_size)
                c.setFillColor(colors.HexColor("#475569"))
                c.drawString(
                    x + pad_x,
                    meta_y,
                    _truncate_text(meta_text, "Helvetica", meta_size, inner_w),
                )

            # Vector Code128 Barcode with safe quiet zones
            code_str = str(item.get("barcode", "")).strip()
            bar_h = cfg["bar_height"]
            available_bar_h = max(8.5 * mm, (meta_y - 2.0 * mm) - (y + 5.8 * mm))
            bar_h = min(bar_h, available_bar_h)

            # Compute ideal barWidth so the barcode fits nicely with quiet zones
            max_bar_area_w = inner_w - 2.0 * mm
            probe = code128.Code128(code_str, barHeight=bar_h, barWidth=1.0, quiet=True)
            natural_w = probe.width or 1.0
            bar_w = min(1.35, max(0.55, max_bar_area_w / natural_w))
            bc = code128.Code128(code_str, barHeight=bar_h, barWidth=bar_w, quiet=True)

            bc_x = x + (cell_w - bc.width) / 2.0
            bc_y = y + 5.6 * mm
            bc.drawOn(c, bc_x, bc_y)

            # Human-readable barcode below bars
            code_size = cfg["code_size"]
            c.setFont("Courier-Bold", code_size)
            c.setFillColor(colors.HexColor("#0f172a"))
            c.drawCentredString(x + cell_w / 2.0, y + 2.1 * mm, code_str)

    c.save()
    return buf.getvalue()
