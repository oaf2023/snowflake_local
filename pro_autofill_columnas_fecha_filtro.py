# ============================================================================
# Archivo         : pro_autofill_columnas_fecha_filtro.py
# Descripción     : Valida y completa columnas_fecha_filtro (estricto) consultando
#                   metadata real en SQL Server (sys.columns/sys.types) por país.
# Autor           : Oscar Fontana / AI Agent
# Fecha           : 2026-02-27
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python pro_autofill_columnas_fecha_filtro.py --pais CHILE --write
# ============================================================================

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _extract_candidates(raw: Any) -> List[str]:
    """/* ============================================================================
 * Función         : _extract_candidates
 * Descripción  : Extrae lista ordenada de candidatos (nombres de columna) desde
                  distintos formatos soportados en config_descarga.json.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : None
 * Ingesta            : raw (Any)
 * Devolución     : List[str]
 * Uso                  : cols = _extract_candidates(cfg_value)
 * ============================================================================ */"""
    if raw is None:
        return []
    if isinstance(raw, str):
        s = raw.strip()
        return [s] if s else []
    if isinstance(raw, dict):
        return _extract_candidates(raw.get("candidates"))
    if isinstance(raw, (list, tuple)):
        if raw and all(isinstance(x, (list, tuple)) for x in raw):
            out: List[str] = []
            for item in raw:
                out.extend(_extract_candidates(item))
            return [c for c in out if c]
        if len(raw) >= 2 and isinstance(raw[1], str):
            s = raw[1].strip()
            return [s] if s else []
    return []


def _load_json(path: Path) -> Dict[str, Any]:
    """/* ============================================================================
 * Función         : _load_json
 * Descripción  : Carga JSON desde disco con encoding UTF-8.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : None
 * Ingesta            : path (Path)
 * Devolución     : Dict[str, Any]
 * Uso                  : data = _load_json(Path('config/config_descarga.json'))
 * ============================================================================ */"""
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: Path, data: Dict[str, Any]) -> None:
    """/* ============================================================================
 * Función         : _save_json
 * Descripción  : Guarda JSON a disco con indentación estable y UTF-8.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : None
 * Ingesta            : path (Path), data (Dict[str, Any])
 * Devolución     : None
 * Uso                  : _save_json(path, data)
 * ============================================================================ */"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _fetch_table_columns(cursor: Any, table_base: str) -> List[Dict[str, Any]]:
    """/* ============================================================================
 * Función         : _fetch_table_columns
 * Descripción  : Obtiene metadata de columnas desde SQL Server para una tabla o
                  vista (sys.columns/sys.types/sys.default_constraints).
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : SQL Server
 * Ingesta            : cursor, table_base (str)
 * Devolución     : List[Dict[str, Any]] (column_id, name, type, max_length, precision, scale, is_nullable, default)
 * Uso                  : cols = _fetch_table_columns(cur, 'MAEGC_PRODUCTO')
 * ============================================================================ */"""
    q = (
        "SELECT c.column_id, c.name, t.name AS data_type, "
        "c.max_length, c.precision, c.scale, c.is_nullable, dc.definition "
        "FROM sys.columns c "
        "JOIN sys.objects o ON o.object_id = c.object_id "
        "JOIN sys.types t ON t.user_type_id = c.user_type_id "
        "LEFT JOIN sys.default_constraints dc ON dc.object_id = c.default_object_id "
        "WHERE o.type IN ('U','V') AND UPPER(o.name) = UPPER(?) "
        "ORDER BY c.column_id"
    )
    cursor.execute(q, (table_base,))
    rows = cursor.fetchall() or []

    out: List[Dict[str, Any]] = []
    for r in rows:
        out.append(
            {
                "column_id": int(r[0]) if r[0] is not None else None,
                "name": str(r[1]) if r[1] is not None else "",
                "data_type": str(r[2]) if r[2] is not None else "",
                "max_length": int(r[3]) if r[3] is not None else None,
                "precision": int(r[4]) if r[4] is not None else None,
                "scale": int(r[5]) if r[5] is not None else None,
                "is_nullable": bool(r[6]) if r[6] is not None else True,
                "default": str(r[7]) if r[7] is not None else "",
            }
        )
    return out


def _fetch_table_columns_from_csv(table_base: str) -> List[Dict[str, Any]]:
    """/* ============================================================================
 * Función         : _fetch_table_columns_from_csv
 * Descripción  : Obtiene metadata de columnas desde mapeo/mapeos_tablas/{TABLA}.csv
                  como fallback cuando no hay conectividad a SQL Server.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : Archivos locales (CSV)
 * Ingesta            : table_base (str)
 * Devolución     : List[Dict[str, Any]]
 * Uso                  : cols = _fetch_table_columns_from_csv('MAEGC_PRODUCTO')
 * ============================================================================ */"""
    import csv

    base = str(table_base or "").replace("dbo.", "").split(".")[-1].strip().upper()
    csv_path = Path("mapeo") / "mapeos_tablas" / f"{base}.csv"
    if not csv_path.exists():
        return []

    out: List[Dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            try:
                out.append(
                    {
                        "column_id": int(float((r.get("POSICION") or "").strip() or 0)) or None,
                        "name": str(r.get("NOMBRE_COLUMNA") or "").strip(),
                        "data_type": str(r.get("TIPO_DATO") or "").strip(),
                        "max_length": (
                            int(float(r.get("LONGITUD_MAX")))
                            if (r.get("LONGITUD_MAX") not in (None, "", "-1"))
                            else None
                        ),
                        "precision": (
                            int(float(r.get("PRECISION_NUMERICA")))
                            if (r.get("PRECISION_NUMERICA") not in (None, ""))
                            else None
                        ),
                        "scale": (
                            int(float(r.get("ESCALA_NUMERICA")))
                            if (r.get("ESCALA_NUMERICA") not in (None, ""))
                            else None
                        ),
                        "is_nullable": str(r.get("PERMITE_NULOS") or "YES").strip().upper() != "NO",
                        "default": str(r.get("VALOR_DEFAULT") or "").strip(),
                    }
                )
            except Exception:
                continue

    # Orden estable por column_id
    out.sort(key=lambda x: (x.get("column_id") is None, x.get("column_id") or 0))
    return out


def _descriptor_for_column(col: Dict[str, Any]) -> List[str]:
    """/* ============================================================================
 * Función         : _descriptor_for_column
 * Descripción  : Construye el descriptor JSON (8 campos) usado por columnas_fecha_filtro.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : None
 * Ingesta            : col (Dict[str, Any])
 * Devolución     : List[str] (descriptor)
 * Uso                  : desc = _descriptor_for_column(col)
 * ============================================================================ */"""
    data_type = (col.get("data_type") or "").strip().lower()
    max_length = col.get("max_length")
    precision = col.get("precision")
    scale = col.get("scale")

    # sys.columns.max_length en SQL Server: NVARCHAR/NCHAR viene en bytes (2 bytes por char).
    # Para mantener consistencia con los CSV locales (longitud en caracteres), normalizamos.
    if data_type in ("nvarchar", "nchar") and isinstance(max_length, int) and max_length > 0:
        max_length = int(max_length / 2)

    length_str = ""
    if data_type in ("varchar", "nvarchar", "char", "nchar", "binary", "varbinary"):
        length_str = "" if max_length is None else str(max_length)

    precision_str = "" if precision is None else str(precision)
    scale_str = "" if scale is None else str(scale)

    # Para no introducir ruido en descriptores de datetime, dejamos precision/scale vacíos.
    if data_type in ("date", "datetime", "datetime2", "smalldatetime", "datetimeoffset"):
        precision_str = ""
        scale_str = ""

    permite_nulos = "YES" if bool(col.get("is_nullable", True)) else "NO"
    default_def = (col.get("default") or "").strip()

    return [
        "" if col.get("column_id") is None else str(col.get("column_id")),
        str(col.get("name") or "").strip(),
        str(col.get("data_type") or "").strip(),
        length_str,
        precision_str,
        scale_str,
        permite_nulos,
        default_def,
    ]


def _pick_best_date_column(
    columns: List[Dict[str, Any]],
    prefer_order: List[str],
) -> Optional[Dict[str, Any]]:
    """/* ============================================================================
 * Función         : _pick_best_date_column
 * Descripción  : Elige la mejor columna fecha/datetime según una lista de preferencia.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : None
 * Ingesta            : columns (List[Dict]), prefer_order (List[str])
 * Devolución     : Optional[Dict[str, Any]]
 * Uso                  : best = _pick_best_date_column(cols, ['fUsuarioReg', ...])
 * ============================================================================ */"""
    allowed = {"date", "datetime", "datetime2", "smalldatetime", "datetimeoffset"}
    by_name_upper = {str(c.get("name") or "").upper(): c for c in columns}

    for pref in prefer_order:
        c = by_name_upper.get(str(pref).upper())
        if not c:
            continue
        t = str(c.get("data_type") or "").strip().lower()
        if t in allowed:
            return c

    # Fallback: primera columna date/datetime por orden (column_id)
    for c in columns:
        t = str(c.get("data_type") or "").strip().lower()
        if t in allowed:
            return c

    return None


def _is_valid_date_column(columns: List[Dict[str, Any]], col_name: str) -> Tuple[bool, str]:
    """/* ============================================================================
 * Función         : _is_valid_date_column
 * Descripción  : Verifica si col_name existe y es de tipo fecha/datetime.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : None
 * Ingesta            : columns (List[Dict]), col_name (str)
 * Devolución     : (ok, tipo_encontrado)
 * Uso                  : ok, t = _is_valid_date_column(cols, 'fUsuarioReg')
 * ============================================================================ */"""
    allowed = {"date", "datetime", "datetime2", "smalldatetime", "datetimeoffset"}
    target = str(col_name or "").strip().upper()
    for c in columns:
        if str(c.get("name") or "").strip().upper() != target:
            continue
        t = str(c.get("data_type") or "").strip().lower()
        return (t in allowed), t
    return False, ""


def main() -> int:
    """/* ============================================================================
 * Función         : main
 * Descripción  : Entry-point CLI. Recorre países/tablas, valida `columnas_fecha_filtro`
                  y opcionalmente escribe sugerencias de columnas fecha válidas.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : SQL Server (vía ajuste.agents.ConnectionAgent)
 * Ingesta            : args CLI
 * Devolución     : int (exit code)
 * Uso                  : python pro_autofill_columnas_fecha_filtro.py --write
 * ============================================================================ */"""
    parser = argparse.ArgumentParser(
        description="Valida/completa columnas_fecha_filtro consultando metadata MSSQL (modo pro)."
    )
    parser.add_argument(
        "--config",
        default=str(Path("config") / "config_descarga.json"),
        help="Ruta al config_descarga.json (default: config/config_descarga.json)",
    )
    parser.add_argument(
        "--pais",
        default="",
        help="Filtra a un país (CHILE/COLOMBIA/ECUADOR/PERU). Por defecto recorre todos.",
    )
    parser.add_argument(
        "--source",
        default="auto",
        choices=["auto", "mssql", "csv"],
        help="Fuente de metadata: auto (intenta MSSQL y cae a CSV), mssql o csv.",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Si se indica, actualiza el JSON en disco con sugerencias.",
    )
    args = parser.parse_args()

    config_path = Path(args.config)
    cfg = _load_json(config_path)

    pais_filter = str(args.pais or "").strip().upper()
    paises_obj = (cfg.get("paises_objetivo") or {})
    if pais_filter:
        if pais_filter not in paises_obj:
            print(f"ERROR: país no existe en config_descarga.json: {pais_filter}")
            return 2
        paises_obj = {pais_filter: paises_obj[pais_filter]}

    prefer_order = [
        "fUsuarioReg",
        "fUsuarioMod",
        "fEmision",
        "fInicial",
        "fHasta",
        "TRXDATE",
        "CREATDDT",
        "DOCDATE",
        "DUEDATE",
        "CONTSTARTDTE",
        "fAjuste",
        "fVencimiento",
    ]

    # Import tardío (evita requerir drivers si se usa --source csv).
    ConnectionAgent = None
    if args.source in ("auto", "mssql"):
        try:
            from ajuste.agents import ConnectionAgent  # type: ignore
        except Exception as exc:
            if args.source == "mssql":
                print(f"ERROR: no se pudo importar ConnectionAgent para MSSQL: {exc}")
                return 2
            ConnectionAgent = None

    total_tables = 0
    updated = 0
    no_date_cols = 0
    invalid = 0

    for pais, pdata in paises_obj.items():
        tablas = (pdata.get("tablas_a_procesar") or [])
        col_map = pdata.get("columnas_fecha_filtro") or {}
        if not isinstance(col_map, dict):
            col_map = {}

        print(f"\n=== {pais} ===")

        use_mssql = args.source in ("auto", "mssql") and ConnectionAgent is not None

        def _process_tables(fetch_mode: str, cursor: Any = None) -> None:
            nonlocal updated, no_date_cols, invalid, total_tables

            print(f"Fuente metadata: {fetch_mode}")
            for t in tablas:
                total_tables += 1
                table_base = str(t or "").replace("dbo.", "").split(".")[-1].strip()
                raw = col_map.get(str(table_base).upper())
                candidates = _extract_candidates(raw)

                try:
                    if fetch_mode == "MSSQL":
                        cols = _fetch_table_columns(cursor, table_base)
                    else:
                        cols = _fetch_table_columns_from_csv(table_base)
                except Exception as exc:
                    print(f"- {table_base}: ERROR metadata({fetch_mode}): {exc}")
                    continue

                configured_ok = False
                configured_col = candidates[0] if candidates else ""
                configured_type = ""
                if configured_col:
                    configured_ok, configured_type = _is_valid_date_column(cols, configured_col)

                best = _pick_best_date_column(cols, prefer_order)
                best_name = str(best.get("name") if best else "").strip()
                best_type = str(best.get("data_type") if best else "").strip()

                if not best:
                    no_date_cols += 1
                    if configured_col:
                        print(f"- {table_base}: SIN_COLUMNA_FECHA (config='{configured_col}', tipo='{configured_type or 'N/A'}')")
                    else:
                        print(f"- {table_base}: SIN_COLUMNA_FECHA (config vacío)")
                    continue

                if configured_ok:
                    print(f"- {table_base}: OK (config='{configured_col}' tipo='{configured_type}')")
                    continue

                # Config inválida o vacía
                invalid += 1
                reason = "VACIO" if not configured_col else f"INVALIDO(tipo='{configured_type or 'N/A'}')"
                print(f"- {table_base}: {reason} → sugerido='{best_name}' tipo='{best_type}'")

                if args.write:
                    desc = _descriptor_for_column(best)
                    col_map[str(table_base).upper()] = desc
                    updated += 1

        if use_mssql:
            try:
                with ConnectionAgent.mssql_context(pais) as (conn, _driver):
                    cur = conn.cursor()
                    try:
                        cur.execute("SET NOCOUNT ON; SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;")
                    except Exception:
                        pass
                    _process_tables("MSSQL", cursor=cur)
                    try:
                        cur.close()
                    except Exception:
                        pass
            except Exception as exc:
                if args.source == "mssql":
                    print(f"ERROR: no se pudo conectar/consultar SQL Server para {pais}: {exc}")
                    return 3
                _process_tables("CSV")
        else:
            _process_tables("CSV")

        # Persistir cambios a nivel país (si corresponde)
        if args.write:
            cfg.setdefault("paises_objetivo", {}).setdefault(pais, {})["columnas_fecha_filtro"] = col_map

    if args.write and updated > 0:
        _save_json(config_path, cfg)

    print("\n--- Resumen ---")
    print(f"Tablas revisadas: {total_tables}")
    print(f"Config actualizada: {updated} (write={args.write})")
    print(f"Tablas sin columna fecha: {no_date_cols}")
    print(f"Tablas con config inválida/vacía (y con sugerencia): {invalid}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
