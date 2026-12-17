"""Process approved PDF bytes without access to host files or the network."""

import base64
import io
import json
import sys

from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Preformatted, SimpleDocTemplate, Spacer


FONT = "/tmp/plugin/runtime/DejaVuSans.ttf"


def positive_int(value, name, maximum):
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError(f"{name} must be between 1 and {maximum}.")
    return value


def process(args, files):
    action = args["accion"]
    readers = {}

    def reader(token):
        if token not in readers:
            source = PdfReader(io.BytesIO(base64.b64decode(files[token], validate=True)))
            if source.is_encrypted:
                raise ValueError("Encrypted PDFs are not supported.")
            readers[token] = source
        return readers[token]

    if action in ("leer", "ocr"):
        source = reader(args["ruta"])
        first = positive_int(args.get("pagina", 1), "Page", len(source.pages))
        count = positive_int(args.get("cantidad", 1), "Page count", 3 if action == "ocr" else 10)
        if first + count - 1 > len(source.pages):
            raise ValueError("Requested pages exceed the document.")
        parts, remaining = [], 4500
        for number in range(first, first + count):
            text = source.pages[number - 1].extract_text() if action == "leer" else ""
            parts.append({"pagina": number, "texto": text[:remaining], "truncado": len(text) > remaining})
            remaining -= min(remaining, len(text))
        names = list(source.get_fields() or {})
        start = args.get("inicio_campo", 0)
        if type(start) is not int or start < 0:
            raise ValueError("The field offset must be a non-negative integer.")
        selected = names[start:start + 10]
        metadata = source.metadata or {}
        return {"result": {
            "paginas_totales": len(source.pages),
            "metadatos": {key: str(metadata[key])[:200] for key in ("/Title", "/Author", "/Subject")
                          if key in metadata},
            "campos": [name[:100] for name in selected],
            "campos_truncados": start + 10 < len(names) or any(len(name) > 100 for name in selected),
            "siguiente_campo": start + 10 if start + 10 < len(names) else None,
            "paginas": parts,
        }}

    text = args.get("texto")
    if action in ("crear", "anotar") and (
        not isinstance(text, str) or not text.strip() or len(text) > 4000
    ):
        raise ValueError("PDF text must contain 1 to 4000 characters.")
    if action == "paginas":
        pages = args.get("paginas")
        if not isinstance(pages, list) or not 1 <= len(pages) <= 100:
            raise ValueError("Provide 1 to 100 pages.")
        for item in pages:
            positive_int(item.get("pagina"), "Page", len(reader(item["ruta"]).pages))
    elif action in ("anotar", "formulario"):
        source = reader(args["ruta"])
        if action == "anotar":
            page_number = positive_int(args.get("pagina"), "Page", len(source.pages))
        else:
            fields = args.get("campos")
            available = source.get_fields() or {}
            if not isinstance(fields, dict) or not fields or any(
                not isinstance(k, str) or not isinstance(v, str) or k not in available for k, v in fields.items()
            ):
                raise ValueError("Provide existing field names with text values.")

    output = io.BytesIO()
    if action == "crear":
        pdfmetrics.registerFont(TTFont("BrainMonkeyUnicode", FONT))
        style = ParagraphStyle("Body", fontName="BrainMonkeyUnicode", fontSize=10, leading=14)
        story = [Preformatted(line, style, maxLineLength=90) if line else Spacer(1, 14)
                 for line in text.splitlines()]
        SimpleDocTemplate(output, pagesize=A4).build(story)
    else:
        writer = PdfWriter()
        if action == "paginas":
            for item in pages:
                writer.add_page(reader(item["ruta"]).pages[item["pagina"] - 1])
        else:
            writer = PdfWriter(clone_from=source)
            if action == "anotar":
                page = writer.pages[page_number - 1]
                overlay = io.BytesIO()
                drawing = canvas.Canvas(overlay, pagesize=(float(page.mediabox.width), float(page.mediabox.height)))
                pdfmetrics.registerFont(TTFont("BrainMonkeyUnicode", FONT))
                drawing.setFont("BrainMonkeyUnicode", 10)
                lines = text.splitlines()
                if len(lines) > 30 or any(len(line) > 100 for line in lines):
                    raise ValueError("Annotation is too long; use at most 30 lines of 100 characters.")
                obj = drawing.beginText(36, float(page.mediabox.height) - 48)
                for line in lines:
                    obj.textLine(line)
                drawing.drawText(obj)
                drawing.save()
                page.merge_page(PdfReader(io.BytesIO(overlay.getvalue())).pages[0])
            else:
                for page in writer.pages:
                    if page.get("/Annots"):
                        writer.update_page_form_field_values(page, fields, auto_regenerate=False)
        writer.write(output)
    if output.tell() > 60_000_000:
        raise ValueError("Generated PDF exceeds the 60 MB limit.")
    return {"pdf": base64.b64encode(output.getvalue()).decode("ascii")}


if __name__ == "__main__":
    request = json.load(sys.stdin)
    print(json.dumps(process(request["arguments"], request["files"]), ensure_ascii=False))
