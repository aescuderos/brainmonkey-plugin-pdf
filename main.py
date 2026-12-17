import base64
import json
import sys

import pdf_worker


def call(name, arguments):
    print(json.dumps({"call": name, "arguments": arguments}, ensure_ascii=False), flush=True)
    return json.loads(json.loads(sys.stdin.readline())["response"])


def read_handle(source):
    result = bytearray()
    while len(result) < source["size"]:
        part = call("binary_chunk", {"handle": source["handle"], "offset": len(result)})
        chunk = base64.b64decode(part["data"], validate=True)
        if not chunk:
            raise ValueError("The binary input ended unexpectedly.")
        result.extend(chunk)
    return bytes(result)


args = json.loads(sys.stdin.readline())["arguments"]
action = args.get("accion")
if action not in ("leer", "ocr", "crear", "paginas", "anotar", "formulario"):
    raise ValueError("Unknown PDF action.")
translated = dict(args)
files, handles, total = {}, {}, 0


def input_file(path):
    global total
    if not isinstance(path, str):
        raise ValueError("An absolute path is required.")
    if path not in handles:
        source = call("read_binary", {"path": path})
        total += source["size"]
        if total > 60_000_000:
            raise ValueError("Combined PDF inputs exceed the 60 MB limit.")
        token = str(len(handles))
        handles[path] = (token, source)
        files[token] = base64.b64encode(read_handle(source)).decode("ascii")
    return handles[path][0]


if action in ("leer", "ocr", "anotar", "formulario"):
    translated["ruta"] = input_file(args.get("ruta"))
elif action == "paginas":
    pages = args.get("paginas")
    if not isinstance(pages, list) or not 1 <= len(pages) <= 100:
        raise ValueError("Provide 1 to 100 pages.")
    translated["paginas"] = []
    for item in pages:
        if not isinstance(item, dict):
            raise ValueError("Each page requires ruta and pagina.")
        translated["paginas"].append({**item, "ruta": input_file(item.get("ruta"))})

if action not in ("leer", "ocr"):
    destination = args.get("destino")
    if not isinstance(destination, str) or not destination.lower().endswith(".pdf"):
        raise ValueError("The destination must have a .pdf extension.")
    translated.pop("destino", None)
response = pdf_worker.process(translated, files)
if action == "ocr":
    language = args.get("idioma", "spa+eng")
    if language not in ("spa", "eng", "spa+eng"):
        raise ValueError("OCR language must be spa, eng or spa+eng.")
    handle = handles[args["ruta"]][1]["handle"]
    remaining = 4500
    for page in response["result"]["paginas"]:
        number = str(page["pagina"])
        image = call("run_isolated", {"worker": "render", "handle": handle, "arguments": [
            "-f", number, "-l", number, "-r", "120", "-scale-to", "2500", "-singlefile", "-png"
        ]})
        text_source = call("run_isolated", {"worker": "ocr", "handle": image["handle"],
                                            "arguments": ["stdin", "stdout", "-l", language]})
        text = read_handle(text_source).decode("utf-8")
        page["texto"] = text[:remaining]
        page["truncado"] = len(text) > remaining
        remaining -= min(remaining, len(text))
if action in ("leer", "ocr"):
    result = response["result"]
else:
    output = base64.b64decode(response["pdf"], validate=True)
    call("create_binary", {"path": destination, "size": len(output)})
    for offset in range(0, len(output), 60_000):
        call("write_chunk", {"offset": offset, "data": base64.b64encode(output[offset:offset + 60_000]).decode("ascii")})
    written = call("finish_binary", {})
    result = {"destino": written["path"], "bytes": written["bytes"], "accion": action}
print(json.dumps({"result": result}, ensure_ascii=False), flush=True)
