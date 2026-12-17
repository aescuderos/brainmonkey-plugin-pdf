# BrainMonkey PDF and OCR

An optional [BrainMonkey](https://github.com/aescuderos/brainmonkey) plugin
to read, create and transform local PDFs and extract text from scanned pages.
It operates on approved snapshots in isolated processes.

## Capabilities

The `gestionar_pdf` tool supports:

- `leer`: extract text, metadata and form field names.
- `ocr`: extract text using Tesseract, in Spanish, English or both.
- `crear`: create a PDF from text.
- `paginas`: combine, extract or reorder pages.
- `anotar`: add text at the top of a page.
- `formulario`: fill existing text fields.

Inputs require approval; creating output requires separate one-time approval.
Outputs must be new `.pdf` files and never overwrite existing files.
Encrypted PDFs, digital signatures and in-place editing are not supported.
Inputs are limited to 20 MB each, combined inputs and output to 60 MB; text
reads cover up to ten pages and OCR up to three per request.

## Requirements and build

Use Linux with Python 3, Bubblewrap and enabled Linux user namespaces. The
packager currently targets a Debian-family x86-64 environment with `ldd`,
`dpkg-query`, Poppler's `/usr/bin/pdftoppm`, DejaVu Sans at
`/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf`, and Python dependencies from
the main repository. The OCR runtime must contain Tesseract, its native
libraries, and Spanish/English trained data.

For example, on a compatible Debian-family system with the needed system
packages and package indexes installed, prepare the OCR input tree:

```sh
git submodule update --init plugin_sources/pdf
python3 -m pip install --target .deps -r requirements.txt
mkdir -p .ocr-runtime/packages .ocr-runtime/root
cd .ocr-runtime/packages
apt-get download tesseract-ocr libtesseract5 liblept5 tesseract-ocr-eng tesseract-ocr-spa
for f in ./*.deb; do dpkg-deb -x "$f" ../root; done
cd ../..
python3 package_plugins.py pdf
python3 brainmonkey.py
```

The builder reports missing or unresolved native libraries rather than
producing a usable package. Additional system packages may be necessary on
your distribution. The resulting archive contains native components and is
specific to the build platform. Restart and enable **PDF tools** in **Tools**.
Pass `--replace` only to replace an existing package; changed packages must
be enabled again.

## Security and source

`main.py` brokers approved file snapshots and output creation;
`pdf_worker.py` handles PDF operations. Poppler and Tesseract are declared
isolated workers. The sandbox reduces risk, but documents are untrusted and
no sandbox is a guarantee of safety. Consult the main README for permissions,
limits and test prerequisites. This repository does not include third-party
binaries or trained data; review their licenses when redistributing a package.
