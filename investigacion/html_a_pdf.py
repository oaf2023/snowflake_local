# /* ============================================================================
#  * Archivo         : html_a_pdf.py
#  * Descripción  : Convierte reportes HTML (auditoría/plan) a PDF preservando estilos.
#  * Autor             : AI Agent / Oscar Fontana
#  * Fecha             : 2026-02-25
#  * Versión          : 1.0.2
#  * Lenguaje       : Python 3.10+
#  * Uso                : python investigacion/html_a_pdf.py --input investigacion/info/auditoria_LATEST.html
#  *                     python investigacion/html_a_pdf.py --input investigacion/info --pattern "auditoria_*.html"
#  * ============================================================================ */

from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional, Tuple


# /* ============================================================================
#  * Función         : _resolve_input_path
#  * Descripción  : Resuelve --input de forma robusta (CWD, raíz del repo, carpeta investigacion/).
#   * Fecha            : 2026-02-25
#  * Versión          : 1.0.2
#  * Lenguaje        : Python 3.10+
# * Conexiones    :  None
# * Ingesta            :  raw_input (str)
# * Devolución     :  Path
# * Uso                  : input_path = _resolve_input_path(args.input)
#  * ============================================================================ */
def _resolve_input_path(raw_input: str) -> Path:
    input_path = Path(raw_input)
    if input_path.exists():
        return input_path

    script_dir = Path(__file__).resolve().parent
    repo_root = script_dir.parent

    candidates = [
        repo_root / input_path,
        repo_root / "investigacion" / input_path,
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate

    return input_path


# /* ============================================================================
#  * Función         : _extract_title
#  * Descripción  : Extrae el <title> del HTML si existe, para usarlo como metadata.
#   * Fecha            : 2026-02-25
#  * Versión          : 1.0.0
#  * Lenguaje        : Python 3.10+
# * Conexiones    :  None
# * Ingesta            :  html_text (str)
# * Devolución     :  Optional[str]
# * Uso                  : title = _extract_title(Path('x.html').read_text(encoding='utf-8', errors='replace'))
#  * ============================================================================ */
def _extract_title(html_text: str) -> Optional[str]:
    m = re.search(r"<title>(.*?)</title>", html_text, flags=re.IGNORECASE | re.DOTALL)
    if not m:
        return None
    title = re.sub(r"\s+", " ", m.group(1)).strip()
    return title or None


# /* ============================================================================
#  * Función         : _iter_inputs
#  * Descripción  : Resuelve entradas (archivo/carpeta) + patrón glob a lista de HTML.
#   * Fecha            : 2026-02-25
#  * Versión          : 1.0.0
#  * Lenguaje        : Python 3.10+
# * Conexiones    :  None
# * Ingesta            :  input_path (Path), pattern (str)
# * Devolución     :  List[Path]
# * Uso                  : files = _iter_inputs(Path('info'), 'auditoria_*.html')
#  * ============================================================================ */
def _iter_inputs(input_path: Path, pattern: str) -> List[Path]:
    if input_path.is_file():
        return [input_path]
    if input_path.is_dir():
        return sorted([p for p in input_path.glob(pattern) if p.is_file()])
    raise FileNotFoundError(f"No existe: {input_path}")


# /* ============================================================================
#  * Función         : _resolve_output_path
#  * Descripción  : Determina el output PDF para un HTML dado, usando output_dir si aplica.
#   * Fecha            : 2026-02-25
#  * Versión          : 1.0.0
#  * Lenguaje        : Python 3.10+
# * Conexiones    :  None
# * Ingesta            :  html_path (Path), output_dir (Optional[Path])
# * Devolución     :  Path
# * Uso                  : pdf = _resolve_output_path(Path('a.html'), Path('out'))
#  * ============================================================================ */
def _resolve_output_path(html_path: Path, output_dir: Optional[Path]) -> Path:
    name = html_path.with_suffix(".pdf").name
    if output_dir is None:
        return html_path.with_suffix(".pdf")
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir / name


# /* ============================================================================
#  * Función         : html_to_pdf
#  * Descripción  : Renderiza un HTML local a PDF con Chromium (Playwright), preservando CSS.
#   * Fecha            : 2026-02-25
#  * Versión          : 1.0.0
#  * Lenguaje        : Python 3.10+
# * Conexiones    :  Playwright + Chromium
# * Ingesta            :  html_path (Path), pdf_path (Path), title (Optional[str]), header_footer (bool), format_name (str), landscape (bool)
# * Devolución     :  Tuple[bool, str]
# * Uso                  : ok,msg = html_to_pdf(Path('a.html'), Path('a.pdf'), 'Titulo', True, 'A4', False)
#  * ============================================================================ */
def html_to_pdf(
    html_path: Path,
    pdf_path: Path,
    title: Optional[str],
    header_footer: bool,
    format_name: str,
    landscape: bool,
) -> Tuple[bool, str]:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover
        return False, (
            "Playwright no está instalado. Ejecuta: pip install playwright\n"
            f"Detalle: {exc}"
        )

    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    report_title = (title or html_path.stem).strip()

    header_template = (
        "<div style='font-size:9px; width:100%; padding:0 14px; color:#8BBED8; "
        "font-family: \"JetBrains Mono\", monospace;'>"
        "<span>GENOMMA LAB · "
        + report_title.replace("&", "&amp;")
        + "</span>"
        "</div>"
    )
    footer_template = (
        "<div style='font-size:8px; width:100%; padding:0 14px; color:#3E5F78; "
        "font-family: \"JetBrains Mono\", monospace; display:flex; justify-content:space-between;'>"
        f"<span>{ts}</span>"
        "<span>Página <span class='pageNumber'></span> / <span class='totalPages'></span></span>"
        "</div>"
    )

    file_url = html_path.resolve().as_uri()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(file_url, wait_until="networkidle")
            # Algunas páginas necesitan un pequeño respiro para cargar fuentes remotas
            page.wait_for_timeout(250)

            pdf_kwargs = {
                "path": str(pdf_path),
                "print_background": True,
                "prefer_css_page_size": True,
                "format": format_name,
                "landscape": landscape,
            }
            if header_footer:
                pdf_kwargs.update(
                    {
                        "display_header_footer": True,
                        "header_template": header_template,
                        "footer_template": footer_template,
                        "margin": {"top": "60px", "bottom": "45px", "left": "18px", "right": "18px"},
                    }
                )
            else:
                pdf_kwargs.update(
                    {
                        "display_header_footer": False,
                        "margin": {"top": "18px", "bottom": "18px", "left": "18px", "right": "18px"},
                    }
                )

            page.pdf(**pdf_kwargs)
            browser.close()
        return True, f"PDF generado: {pdf_path}"
    except Exception as exc:
        msg = str(exc)
        hint = ""
        if "Executable doesn't exist" in msg or "chromium" in msg.lower():
            hint = "\nTip: instala Chromium con: python -m playwright install chromium"
        return False, f"Error generando PDF: {msg}{hint}"


# /* ============================================================================
#  * Función         : main
#  * Descripción  : CLI para convertir uno o múltiples HTML a PDF.
#   * Fecha            : 2026-02-25
#  * Versión          : 1.0.2
#  * Lenguaje        : Python 3.10+
# * Conexiones    :  html_to_pdf
# * Ingesta            :  argv (CLI)
# * Devolución     :  int (exit code)
# * Uso                  : python investigacion/html_a_pdf.py --input investigacion/info --pattern "auditoria_*.html"
#  * ============================================================================ */
def main() -> int:
    ap = argparse.ArgumentParser(description="HTML → PDF (auditoría/plan) preservando estilos")
    ap.add_argument(
        "--input",
        required=True,
        help="Ruta a un HTML o a una carpeta con HTMLs.",
    )
    ap.add_argument(
        "--pattern",
        default="auditoria_*.html",
        help="Glob si --input es carpeta. Default: auditoria_*.html",
    )
    ap.add_argument(
        "--output-dir",
        default=None,
        help="Carpeta destino para PDFs (opcional).",
    )
    ap.add_argument(
        "--no-header-footer",
        action="store_true",
        help="Desactiva header/footer con paginado.",
    )
    ap.add_argument(
        "--format",
        default="A4",
        help="Formato de página (A4, Letter, etc.). Default: A4",
    )
    ap.add_argument(
        "--landscape",
        action="store_true",
        default=True,
        help="PDF apaisado (horizontal). Default: activado.",
    )

    args = ap.parse_args()

    input_path = _resolve_input_path(args.input)
    output_dir = Path(args.output_dir) if args.output_dir else None

    html_files = _iter_inputs(input_path, args.pattern)
    if not html_files:
        raise SystemExit(f"No se encontraron HTMLs con patrón '{args.pattern}' en: {input_path}")

    ok_count = 0
    for html_path in html_files:
        html_text = html_path.read_text(encoding="utf-8", errors="replace")
        title = _extract_title(html_text)
        pdf_path = _resolve_output_path(html_path, output_dir)

        ok, msg = html_to_pdf(
            html_path=html_path,
            pdf_path=pdf_path,
            title=title,
            header_footer=(not args.no_header_footer),
            format_name=args.format,
            landscape=args.landscape,
        )
        print(msg)
        ok_count += 1 if ok else 0

    total = len(html_files)
    print(f"\nListo: {ok_count}/{total} PDFs generados")
    return 0 if ok_count == total else 2


if __name__ == "__main__":
    raise SystemExit(main())
