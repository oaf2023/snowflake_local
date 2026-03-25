"""
Nombre: verificar_tablas_tecnicas_sqlserver.py
Fecha: 2026-02-28
Utilidad: Script de control técnico-operativo (Data Readiness) que verifica existencia y cuenta registros
          de los objetos listados en TABLAS_TECNICAS, para múltiples conexiones SQL Server definidas en
          SERVERS_CONFIG dentro del archivo .env (aunque esté en formato dict MULTILÍNEA).
Uso/Integración: Se conecta a SQL Server vía ODBC (pyodbc). No consume APIs externas.
Ejemplo de devolución (pantalla):
  CHILE | dbo.MAEGC_PRODUCTO            | TABLE | SI | 123456 | Conteo metadata | 35ms
  CHILE | dbo.UVWLOC_GL20000_GL30000    | VIEW  | SI | N/A    | Vista (sin count) | 12ms
  PERU  | MOVGC_VTDOCUMENTOVTADET       | N/A   | NO | 0      | No existe | 8ms
Conecta a API: No (conexión a motor SQL Server por ODBC).
"""

from __future__ import annotations

import ast
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from dotenv import load_dotenv

try:
    import pyodbc
except ImportError as exc:
    raise SystemExit("Dependencia faltante: pyodbc. Instalá con: pip install pyodbc") from exc


# =========================
# Dominio: objetos técnicos
# =========================
TABLAS_TECNICAS: List[str] = [
    "MAEGC_PRODUCTO",
    "MAEGC_PRODUCTOEQUIV",
    "MOVGC_VTDOCUMENTOVTACAB",
    "MOVGC_VTDOCUMENTOVTADET",
    "MAEGC_CFPARAMETRO",
    "MAEGC_CFESTADO",
    "MAEGC_CFTIPODOCUMENTO",
    "MAEGC_CFCONCEPTO",
    # PAUSADO: lista de precios deshabilitada temporalmente
    # "MAEGC_CFLISTAPRECIOCAB",
    # "MAEGC_CFLISTAPRECIODET",
    "MAEGC_INVALMACEN",
    "MAEGC_INVLOTE",
    "MAEGC_LINEA",
    "MAEGC_MARCA",
    "MOVGC_DOCUMENTOXDISTRIBUCION",
    "MOVGC_INVAJUSTECAB",
    "MOVGC_INVAJUSTEDET",
    "MOVGC_INVAJUSTELOTEDET",
    "MOVGC_INVALMACENXLOTE",
    "MOVGC_CENSOSUDDIFERENCIAPRECIOS",
    "GL00100",
    "GL20000",
    "UVWLOC_GL20000_GL30000",
    "RM00101",
    "RM00106",
    "RM00201",
    "RM20101",
    "RM40401",
    "IV00101",
    "SOP30200",
    "SOP30300",
]


# =========================
# Helpers operativos
# =========================
def _python_mayor_a_313() -> bool:
    return sys.version_info > (3, 13)


def _safe_bracket(name: str) -> str:
    return "[" + name.replace("]", "]]") + "]"


def _pick_odbc_driver() -> str:
    """
    Priorizamos drivers corporativos modernos. Si no están, devolvemos el primero disponible.
    """
    drivers = []
    try:
        drivers = pyodbc.drivers()
    except Exception:
        drivers = []

    preferred = [
        "ODBC Driver 18 for SQL Server",
        "ODBC Driver 17 for SQL Server",
        "SQL Server",
    ]
    for p in preferred:
        if p in drivers:
            return p

    if drivers:
        return drivers[-1]

    # Fallback “optimista”
    return "ODBC Driver 18 for SQL Server"


def _connect_sqlserver(server: str, database: str, user: str, password: str, timeout: int = 10) -> "pyodbc.Connection":
    driver = _pick_odbc_driver()
    conn_str = (
        f"DRIVER={{{driver}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        f"UID={user};"
        f"PWD={password};"
        "Encrypt=yes;"
        "TrustServerCertificate=yes;"
        f"Connection Timeout={timeout};"
    )
    return pyodbc.connect(conn_str, autocommit=True)


# =========================
# Carga robusta SERVERS_CONFIG (multilínea .env)
# =========================
def _balanced_braces(text: str) -> bool:
    """
    Balancea llaves ignorando contenido dentro de comillas simples/dobles (con escapes).
    Esto permite reconstruir dict Python multilínea desde .env de forma robusta.
    """
    depth = 0
    in_sq = False
    in_dq = False
    esc = False

    for ch in text:
        if esc:
            esc = False
            continue

        if ch == "\\":
            esc = True
            continue

        if ch == "'" and not in_dq:
            in_sq = not in_sq
            continue

        if ch == '"' and not in_sq:
            in_dq = not in_dq
            continue

        if in_sq or in_dq:
            continue

        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1

    return depth == 0 and ("{" in text)


def _load_servers_config() -> Dict[str, Dict[str, str]]:
    """
    Carga SERVERS_CONFIG desde:
    - os.environ si viene completo (poco frecuente en este caso)
    - archivo .env (soporta dict Python MULTILÍNEA, que python-dotenv no parsea bien de forma nativa)
    """
    # 0) Cargar variables normales del .env (para COUNTRIES/COUNT_MODE/etc.)
    load_dotenv()

    # 1) Si el entorno ya trae un dict completo en una sola línea, lo usamos.
    raw_env = (os.getenv("SERVERS_CONFIG") or "").strip()
    if raw_env.startswith("{") and raw_env.endswith("}"):
        cfg = ast.literal_eval(raw_env)
        if not isinstance(cfg, dict):
            raise ValueError("SERVERS_CONFIG debe ser un dict.")
        return cfg  # type: ignore[return-value]

    # 2) Leer y reconstruir desde .env
    env_file = (os.getenv("ENV_FILE") or ".env").strip()
    env_path = Path(env_file)
    if not env_path.exists():
        raise ValueError(f"No se encontró el archivo .env en: {env_path.resolve()}")

    lines = env_path.read_text(encoding="utf-8", errors="ignore").splitlines()

    start_idx: Optional[int] = None
    for i, line in enumerate(lines):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        # admite "SERVERS_CONFIG=..." o "SERVERS_CONFIG = ..."
        if s.startswith("SERVERS_CONFIG") and "=" in s:
            start_idx = i
            break

    if start_idx is None:
        raise ValueError("SERVERS_CONFIG no existe dentro del .env.")

    first_line = lines[start_idx]
    _, rhs = first_line.split("=", 1)
    buf = [rhs.strip()]

    acc = "\n".join(buf).strip()
    j = start_idx

    while not _balanced_braces(acc):
        j += 1
        if j >= len(lines):
            raise ValueError(
                "SERVERS_CONFIG quedó incompleto en el .env (no se encontró cierre de llaves). "
                "Revisá que cierre con '}' correctamente."
            )
        buf.append(lines[j])
        acc = "\n".join(buf).strip()

    # Limpieza por si alguien lo encerró en comillas
    if (acc.startswith('"') and acc.endswith('"')) or (acc.startswith("'") and acc.endswith("'")):
        acc = acc[1:-1].strip()

    try:
        cfg = ast.literal_eval(acc)
    except Exception as e:
        raise ValueError(
            "SERVERS_CONFIG no pudo parsearse como dict Python. "
            "Revisá comillas, comas y cierre de llaves."
        ) from e

    if not isinstance(cfg, dict):
        raise ValueError("SERVERS_CONFIG debe ser un dict Python.")

    # Normalización mínima para evitar sorpresas
    normalized: Dict[str, Dict[str, str]] = {}
    for k, v in cfg.items():
        if not isinstance(k, str) or not isinstance(v, dict):
            continue
        normalized[k.strip().upper()] = {
            "server": str(v.get("server", "")).strip(),
            "database": str(v.get("database", "")).strip(),
            "user": str(v.get("user", "")).strip(),
            "password": str(v.get("password", "")).strip(),
        }
    if not normalized:
        raise ValueError("SERVERS_CONFIG fue leído, pero no se detectaron conexiones válidas.")
    return normalized


# =========================
# Inspección SQL Server
# =========================
@dataclass
class ObjInfo:
    exists: bool
    schema: Optional[str] = None
    name: Optional[str] = None
    obj_type: Optional[str] = None  # 'U' table, 'V' view
    type_desc: Optional[str] = None
    object_id: Optional[int] = None


def _find_object(conn: "pyodbc.Connection", obj_name: str, schema_preference: str = "dbo") -> ObjInfo:
    sql = """
    SELECT TOP (10)
        s.name AS schema_name,
        o.name AS object_name,
        o.type AS object_type,
        o.type_desc AS type_desc,
        o.object_id
    FROM sys.objects o
    JOIN sys.schemas s ON s.schema_id = o.schema_id
    WHERE o.name = ?
      AND o.type IN ('U', 'V')
    ORDER BY CASE WHEN s.name = ? THEN 0 ELSE 1 END, s.name;
    """
    cur = conn.cursor()
    rows = cur.execute(sql, (obj_name, schema_preference)).fetchall()
    if not rows:
        return ObjInfo(exists=False)

    r = rows[0]
    return ObjInfo(
        exists=True,
        schema=r.schema_name,
        name=r.object_name,
        obj_type=r.object_type,
        type_desc=r.type_desc,
        object_id=int(r.object_id),
    )


def _count_rows_table_metadata(conn: "pyodbc.Connection", object_id: int) -> int:
    sql = """
    SELECT COALESCE(SUM(row_count), 0) AS rows_cnt
    FROM sys.dm_db_partition_stats
    WHERE object_id = ?
      AND index_id IN (0, 1);
    """
    cur = conn.cursor()
    row = cur.execute(sql, (object_id,)).fetchone()
    return int(row.rows_cnt) if row else 0


def _count_rows_exact(conn: "pyodbc.Connection", schema: str, obj_name: str) -> int:
    sql = f"SELECT COUNT_BIG(1) AS rows_cnt FROM {_safe_bracket(schema)}.{_safe_bracket(obj_name)};"
    cur = conn.cursor()
    row = cur.execute(sql).fetchone()
    return int(row.rows_cnt) if row else 0


# =========================
# Resultados
# =========================
@dataclass
class CheckRow:
    pais: str
    objeto: str
    tipo: str
    existe: str
    filas: str
    detalle: str
    ms: int


def _check_country(
    pais: str,
    cfg: Dict[str, str],
    objetos: Sequence[str],
    schema_preference: str,
    count_mode: str,  # metadata | exact
) -> List[CheckRow]:
    out: List[CheckRow] = []

    t0 = time.time()
    try:
        conn = _connect_sqlserver(
            server=cfg["server"],
            database=cfg["database"],
            user=cfg["user"],
            password=cfg["password"],
            timeout=10,
        )
    except Exception as e:
        return [
            CheckRow(
                pais=pais,
                objeto="(CONEXION)",
                tipo="N/A",
                existe="NO",
                filas="N/A",
                detalle=f"Bloqueo operativo: error de conexión -> {e}",
                ms=int((time.time() - t0) * 1000),
            )
        ]

    for obj in objetos:
        t_obj = time.time()
        try:
            info = _find_object(conn, obj, schema_preference=schema_preference)

            if not info.exists:
                out.append(
                    CheckRow(
                        pais=pais,
                        objeto=obj,
                        tipo="N/A",
                        existe="NO",
                        filas="0",
                        detalle="No existe (sys.objects: U/V).",
                        ms=int((time.time() - t_obj) * 1000),
                    )
                )
                continue

            fq_name = f"{info.schema}.{info.name}" if info.schema and info.name else obj

            # Vista: por governance/performance evitamos COUNT(*)
            if info.obj_type == "V":
                out.append(
                    CheckRow(
                        pais=pais,
                        objeto=fq_name,
                        tipo="VIEW",
                        existe="SI",
                        filas="N/A",
                        detalle="Vista detectada (sin COUNT para evitar impacto).",
                        ms=int((time.time() - t_obj) * 1000),
                    )
                )
                continue

            # Tabla
            if not info.object_id or not info.schema or not info.name:
                out.append(
                    CheckRow(
                        pais=pais,
                        objeto=fq_name,
                        tipo="TABLE",
                        existe="SI",
                        filas="?",
                        detalle="Metadata incompleta (object_id/schema/name).",
                        ms=int((time.time() - t_obj) * 1000),
                    )
                )
                continue

            if count_mode == "exact":
                cnt = _count_rows_exact(conn, info.schema, info.name)
                detail = "Conteo exacto (COUNT_BIG)."
            else:
                cnt = _count_rows_table_metadata(conn, info.object_id)
                detail = "Conteo por metadata (dm_db_partition_stats)."

            out.append(
                CheckRow(
                    pais=pais,
                    objeto=fq_name,
                    tipo="TABLE",
                    existe="SI",
                    filas=str(cnt),
                    detalle=detail,
                    ms=int((time.time() - t_obj) * 1000),
                )
            )

        except Exception as e:
            out.append(
                CheckRow(
                    pais=pais,
                    objeto=obj,
                    tipo="N/A",
                    existe="?",
                    filas="?",
                    detalle=f"Error técnico: {e}",
                    ms=int((time.time() - t_obj) * 1000),
                )
            )

    try:
        conn.close()
    except Exception:
        pass

    return out


def _print_table(rows: List[CheckRow]) -> None:
    headers = ["PAIS", "OBJETO", "TIPO", "EXISTE", "FILAS", "DETALLE", "MS"]
    data = [[r.pais, r.objeto, r.tipo, r.existe, r.filas, r.detalle, str(r.ms)] for r in rows]

    widths = [len(h) for h in headers]
    for row in data:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))

    def fmt(row: Sequence[str]) -> str:
        return " | ".join(str(c).ljust(widths[i]) for i, c in enumerate(row))

    sep = "-+-".join("-" * w for w in widths)

    print(fmt(headers))
    print(sep)
    for row in data:
        print(fmt(row))


# =========================
# Main
# =========================
def main() -> int:
    servers = _load_servers_config()

    schema_preference = (os.getenv("SCHEMA_PREFERENCE") or "dbo").strip()
    count_mode = (os.getenv("COUNT_MODE") or "metadata").strip().lower()
    if count_mode not in {"metadata", "exact"}:
        count_mode = "metadata"

    countries_env = (os.getenv("COUNTRIES") or "").strip()
    if countries_env:
        wanted = {c.strip().upper() for c in countries_env.split(",") if c.strip()}
        servers = {k: v for k, v in servers.items() if k.strip().upper() in wanted}

    if not servers:
        print("[WARN] No hay servidores para procesar (revisar COUNTRIES o SERVERS_CONFIG).")
        return 1

    print(f"[BOOT] Control técnico de objetos | modo_conteo={count_mode} | schema_preference={schema_preference}")
    print(f"[BOOT] Python={sys.version.split()[0]} | concurrencia={'SI' if _python_mayor_a_313() else 'NO'}")
    print(f"[BOOT] Paises objetivo: {', '.join(sorted(servers.keys()))}")
    print("")

    all_rows: List[CheckRow] = []

    if _python_mayor_a_313():
        from concurrent.futures import ThreadPoolExecutor, as_completed

        max_workers = min(8, len(servers))
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            future_map = {
                ex.submit(_check_country, pais, cfg, TABLAS_TECNICAS, schema_preference, count_mode): pais
                for pais, cfg in servers.items()
            }
            for fut in as_completed(future_map):
                all_rows.extend(fut.result())
    else:
        for pais, cfg in servers.items():
            all_rows.extend(_check_country(pais, cfg, TABLAS_TECNICAS, schema_preference, count_mode))

    # Orden ejecutivo: faltantes primero por país
    def sort_key(r: CheckRow) -> Tuple[str, int, str]:
        missing_first = 0 if r.existe == "NO" else 1
        return (r.pais, missing_first, r.objeto)

    all_rows.sort(key=sort_key)

    _print_table(all_rows)

    total = len(all_rows)
    faltan = sum(1 for r in all_rows if r.existe == "NO")
    cobertura = round((1 - (faltan / max(total, 1))) * 100, 2)

    print("")
    print(f"[KPI] Objetos verificados: {total} | Faltantes: {faltan} | Cobertura técnica: {cobertura}%")

    # Exit code “operativo”: 0 si todo OK, 2 si hay faltantes
    return 0 if faltan == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())