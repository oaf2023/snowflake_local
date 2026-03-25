# ============================================================================
# Archivo         : actualizar_docs.py
# Descripción     : Actualiza/crea los DOCX de control: version_y_modificacion e indice_trabajo.
# Autor           : AI Agent / Oscar Fontana
# Fecha           : 2026-02-25
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python actualizar_docs.py --files ajuste/agents.py ajuste/ui_components.py --change "..." --author "AI Agent"
# ============================================================================

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional


@dataclass
class ScriptHeader:
    file: str
    description: str
    author: str
    date: str
    version: str
    language: str
    usage: str


# ============================================================================
# Función         : _extract_header
# Descripción     : Lee la cabecera estándar (líneas con '# Campo : valor') de un script.
# Fecha           : 2026-02-25
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : None
# Ingesta         : script_path (Path)
# Devolución      : ScriptHeader
# Uso             : header = _extract_header(Path('ajuste/agents.py'))
# ============================================================================
def _extract_header(script_path: Path) -> ScriptHeader:
    header: Dict[str, str] = {
        "Archivo": script_path.name,
        "Descripción": "",
        "Autor": "",
        "Fecha": "",
        "Versión": "",
        "Lenguaje": "",
        "Uso": "",
    }

    try:
        with script_path.open("r", encoding="utf-8") as f:
            for _ in range(120):
                raw = f.readline()
                if not raw:
                    break

                line = raw.strip("\n")
                stripped = line.strip()
                if not stripped:
                    continue

                # Acepta múltiples estilos de comentario:
                # - '# Campo : valor'
                # - bloques estilo '/* ... */' comentados con '#', donde aparecen líneas tipo '* Campo : valor'
                # - también soporta que el archivo use directamente '/* ... */' (poco común en Python)
                if stripped.startswith("#"):
                    content = stripped.lstrip("#").strip()
                elif stripped.startswith("*"):
                    content = stripped.lstrip("*").strip()
                elif stripped.startswith("/*") or stripped.startswith("*/"):
                    continue
                else:
                    # No es una línea de comentario reconocible: ignorar
                    continue

                # Si venimos de un bloque '/* ... */', puede empezar con '*'
                if content.startswith("*"):
                    content = content.lstrip("*").strip()

                if ":" not in content:
                    continue

                key_part, value_part = content.split(":", 1)
                key = key_part.strip()
                value = value_part.strip()
                if key in header:
                    header[key] = value
    except Exception:
        # Si no se puede leer, devolvemos defaults razonables.
        pass

    return ScriptHeader(
        file=header.get("Archivo") or script_path.name,
        description=header.get("Descripción") or "",
        author=header.get("Autor") or "",
        date=header.get("Fecha") or "",
        version=header.get("Versión") or "",
        language=header.get("Lenguaje") or "Python",
        usage=header.get("Uso") or "",
    )


# ============================================================================
# Función         : _load_doc
# Descripción     : Abre o crea un documento DOCX.
# Fecha           : 2026-02-25
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : python-docx
# Ingesta         : doc_path (Path), title (str)
# Devolución      : Document
# Uso             : doc = _load_doc(Path('indice_trabajo.docx'), 'Índice de trabajo')
# ============================================================================
def _load_doc(doc_path: Path, title: str):
    import importlib

    docx = importlib.import_module("docx")

    if doc_path.exists():
        return docx.Document(str(doc_path))

    doc = docx.Document()
    doc.add_heading(title, level=1)
    doc.save(str(doc_path))
    return doc


# ============================================================================
# Función         : _ensure_table
# Descripción     : Asegura una tabla con headers (crea si no existe).
# Fecha           : 2026-02-25
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : python-docx
# Ingesta         : doc (Document), headers (List[str])
# Devolución      : Table
# Uso             : table = _ensure_table(doc, ['A','B'])
# ============================================================================
def _ensure_table(doc, headers: List[str]):
    if doc.tables:
        table = doc.tables[0]
        # Si la tabla existe pero no tiene headers, los reponemos.
        if table.rows and len(table.rows[0].cells) >= len(headers):
            for i, h in enumerate(headers):
                if not table.rows[0].cells[i].text.strip():
                    table.rows[0].cells[i].text = h
        return table

    table = doc.add_table(rows=1, cols=len(headers))
    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].text = h
    return table


# ============================================================================
# Función         : _find_row_by_first_cell
# Descripción     : Busca una fila cuyo primer celda coincide exactamente.
# Fecha           : 2026-02-25
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : python-docx
# Ingesta         : table (Table), first_cell_text (str)
# Devolución      : Optional[Row]
# Uso             : row = _find_row_by_first_cell(table, 'ajuste/agents.py')
# ============================================================================
def _find_row_by_first_cell(table, first_cell_text: str):
    for row in table.rows[1:]:
        if row.cells and row.cells[0].text.strip() == first_cell_text:
            return row
    return None


# ============================================================================
# Función         : update_indice_trabajo
# Descripción     : Actualiza el archivo indice_trabajo.docx con metadata por script.
# Fecha           : 2026-02-25
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : python-docx
# Ingesta         : repo_root (Path), files (List[Path])
# Devolución      : Path
# Uso             : update_indice_trabajo(Path('.'), [Path('app.py')])
# ============================================================================
def update_indice_trabajo(repo_root: Path, files: List[Path]) -> Path:
    doc_path = repo_root / "indice_trabajo.docx"
    doc = _load_doc(doc_path, "Índice de trabajo")

    headers = [
        "Nombre del script/archivo",
        "Descripción detallada",
        "Lenguaje/Tecnología",
        "Uso previsto",
    ]
    table = _ensure_table(doc, headers)

    for file_path in files:
        rel = file_path.as_posix()
        meta = _extract_header(file_path)

        row = _find_row_by_first_cell(table, rel)
        if row is None:
            row = table.add_row()

        row.cells[0].text = rel
        row.cells[1].text = meta.description
        row.cells[2].text = meta.language
        row.cells[3].text = meta.usage

    doc.save(str(doc_path))
    return doc_path


# ============================================================================
# Función         : update_version_y_modificacion
# Descripción     : Agrega una entrada cronológica a version_y_modificacion.docx.
# Fecha           : 2026-02-25
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : python-docx
# Ingesta         : repo_root (Path), files (List[Path]), change (str), author (str), version (str)
# Devolución      : Path
# Uso             : update_version_y_modificacion(Path('.'), [Path('app.py')], 'Cambio', 'AI', '1.0.0')
# ============================================================================
def update_version_y_modificacion(
    repo_root: Path,
    files: List[Path],
    change: str,
    author: str,
    version: str,
) -> Path:
    doc_path = repo_root / "version_y_modificacion.docx"
    doc = _load_doc(doc_path, "Historial de versiones y modificaciones")

    headers = [
        "Timestamp",
        "Autor/IA",
        "Archivos Modificados",
        "Descripción del cambio",
        "Versión",
    ]
    table = _ensure_table(doc, headers)

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    file_list = "; ".join([p.as_posix() for p in files])

    row = table.add_row()
    row.cells[0].text = timestamp
    row.cells[1].text = author
    row.cells[2].text = file_list
    row.cells[3].text = change
    row.cells[4].text = version

    doc.save(str(doc_path))
    return doc_path


# ============================================================================
# Función         : _parse_args
# Descripción     : Parseo de argumentos CLI.
# Fecha           : 2026-02-25
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : argparse
# Ingesta         : argv (Optional[List[str]])
# Devolución      : argparse.Namespace
# Uso             : args = _parse_args()
# ============================================================================
def _parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Actualiza DOCX de control del proyecto")
    parser.add_argument(
        "--files",
        nargs="+",
        required=True,
        help="Lista de archivos (relativos al repo) que se modificaron/crearon",
    )
    parser.add_argument(
        "--change",
        required=True,
        help="Descripción corta del cambio realizado",
    )
    parser.add_argument(
        "--author",
        default="AI Agent",
        help="Autor/IA a registrar",
    )
    parser.add_argument(
        "--version",
        default="",
        help="Versión a registrar (si se omite, intenta inferirse del primer archivo)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)
    repo_root = Path(__file__).resolve().parent

    files = [repo_root / f for f in args.files]
    missing = [p for p in files if not p.exists()]
    if missing:
        missing_str = ", ".join([str(p) for p in missing])
        raise FileNotFoundError(f"Archivos no encontrados: {missing_str}")

    version = args.version
    if not version:
        version = _extract_header(files[0]).version or ""

    update_indice_trabajo(repo_root, files)
    update_version_y_modificacion(repo_root, files, args.change, args.author, version)

    print("DOCX actualizados:")
    print(f"- {repo_root / 'indice_trabajo.docx'}")
    print(f"- {repo_root / 'version_y_modificacion.docx'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
