# ============================================================================
# Archivo         : investiga.py
# Descripción     : Auditor de dependencias SQL Server para Stored Procedures.
#                   Verifica que cada país (CHILE, COLOMBIA, ECUADOR, PERU)
#                   cuente con las 25 tablas, 2 vistas y 1 función necesarias
#                   para ejecutar todos los SP del inventario.
#                   Genera: HTML dashboard (celeste/gris), CSV matriz, TXT por país.
# Autor           : AI Agent / Oscar Fontana
# Fecha           : 2026-02-25
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python investigacion/investiga.py
#                   (Activar .venv antes: .\.venv\Scripts\Activate.ps1)
# ============================================================================
"""Auditor de dependencias SP — verifica objetos SQL Server por país."""

from __future__ import annotations

import os
import sys
import csv
import json
import time
import logging
import importlib
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP, getcontext
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ─── Precisión Decimal global (IEEE 754 / AGENTS.MD §5) ───────────────────────
getcontext().prec = 28

# ─── Rutas base ──────────────────────────────────────────────────────────────
BASE_DIR  = Path(__file__).parent.parent          # raíz del workspace
INFO_DIR  = Path(__file__).parent / "info"        # salidas de reportes
INFO_DIR.mkdir(parents=True, exist_ok=True)

# ─── Cargar .env ─────────────────────────────────────────────────────────────
sys.path.insert(0, str(BASE_DIR))
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
except ImportError:
    pass  # python-dotenv opcional; ya puede estar en el entorno

# ─── Logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)-7s  %(message)s',
    datefmt='%H:%M:%S',
)
log = logging.getLogger("investiga")

# ─── Detección de drivers ─────────────────────────────────────────────────────
PYMSSQL_OK = importlib.util.find_spec("pymssql") is not None
PYODBC_OK  = importlib.util.find_spec("pyodbc")  is not None

# ─── Config países ───────────────────────────────────────────────────────────
_PAISES_JSON = BASE_DIR / "config" / "paises_config.json"
with open(_PAISES_JSON, encoding="utf-8") as _f:
    PAISES_CONFIG: Dict[str, Any] = json.load(_f)

PAISES = ["CHILE", "COLOMBIA", "ECUADOR", "PERU"]


# ─────────────────────────────────────────────────────────────────────────────
# INVENTARIO DE DEPENDENCIAS
# ─────────────────────────────────────────────────────────────────────────────

# 25 tablas mínimas requeridas
TABLAS_REQUERIDAS: List[str] = [
    "GL00100",
    "RM00101",
    "RM00106",
    "RM00201",
    "RM20101",
    "RM40401",
    "maeGC_CFParametro",
    "maeGC_cfConcepto",
    "maeGC_cfEstado",
    "maeGC_cfTipoDocumento",
    "maeGC_InvAlmacen",
    "maeGC_Linea",
    "maeGC_Marca",
    "maeGC_Producto",
    "maeGC_ProductoEquiv",
    "maeGC_CfListaPrecioCab",
    "maeGC_CfListaPrecioDet",
    "movGC_CENCOSUDDiferenciaPrecios",
    "movGC_DocumentoxDistribucion",
    "movGC_InvAlmacenXLote",
    "movGC_InvAjusteCab",
    "movGC_InvAjusteDet",
    "movGC_InvAjusteLoteDet",
    "movGC_VtDocumentoVtaCab",
    "movGC_VtDocumentoVtaDet",
]

# 2 vistas requeridas
VISTAS_REQUERIDAS: List[str] = [
    "uvwLOC_GL20000_GL30000",
    "uvwLOC_GL11110_GL11111",
]

# 1 función requerida
FUNCIONES_REQUERIDAS: List[str] = [
    "ufnMensajeError",
]

# Trazabilidad SP → objetos que consume
SP_DEPENDENCIAS: Dict[str, List[str]] = {
    "usp_CuentaContraloriaMACROS": [
        "uvwLOC_GL20000_GL30000", "GL00100",
    ],
    "uspGC_ListarDiferenciaPreciosMACROS": [
        "movGC_CENCOSUDDiferenciaPrecios",
        "movGC_VtDocumentoVtaCab",
        "movGC_VtDocumentoVtaDet",
    ],
    "uspGC_ListarClientesMACROS": [
        "RM00101", "RM00106",
    ],
    "uspGC_ListarFillRateXClienteProductoMACROS": [
        "movGC_VtDocumentoVtaCab",
        "movGC_VtDocumentoVtaDet",
        "maeGC_Producto",
        "maeGC_Marca",
    ],
    "uspGC_ListarProductoDetalladoMACROS": [
        "maeGC_Producto", "maeGC_Linea",
        "maeGC_Marca", "maeGC_ProductoEquiv",
    ],
    "uspGC_ListarStockXAlmacenLoteMACROS": [
        "maeGC_CFParametro", "maeGC_InvAlmacen",
        "movGC_InvAlmacenXLote", "maeGC_Producto",
        "maeGC_ProductoEquiv",
    ],
    "uspGC_ObtenerPrecioListaMACROS": [
        "maeGC_CfListaPrecioCab", "maeGC_CfListaPrecioDet",
        "RM00101", "maeGC_Producto",
    ],
    "usp_ReporteCarteraMACROS": [
        "RM20101", "RM00101", "RM40401",
    ],
    "uspLOC_RptLibroDiarioMACROS": [
        "uvwLOC_GL20000_GL30000", "GL00100",
    ],
    "uspLOC_RptLibroMayorMACROS": [
        "uvwLOC_GL20000_GL30000",
        "uvwLOC_GL11110_GL11111",
        "GL00100",
    ],
    "uspGC_RptReporteUnicoDeVentasMACROS": [
        "movGC_DocumentoxDistribucion",
        "movGC_VtDocumentoVtaCab",
        "movGC_VtDocumentoVtaDet",
        "RM00101", "RM00201",
        "maeGC_cfEstado", "maeGC_cfTipoDocumento",
        "maeGC_cfConcepto", "maeGC_CFParametro",
        "maeGC_Producto", "maeGC_Marca",
        "ufnMensajeError",
    ],
    "uspGC_RptReporteUnicoDeVentasMercadoMACROS": [
        "movGC_InvAjusteCab", "movGC_InvAjusteDet",
        "movGC_InvAjusteLoteDet",
        "maeGC_Producto", "maeGC_Marca",
        "ufnMensajeError",
    ],
    "uspGC_RptReporteUnicoDeVentasSellinMACROS": [
        "movGC_DocumentoxDistribucion",
        "movGC_VtDocumentoVtaCab",
        "movGC_VtDocumentoVtaDet",
        "RM00101", "RM00201",
        "maeGC_cfEstado", "maeGC_cfTipoDocumento",
        "maeGC_cfConcepto", "maeGC_CFParametro",
        "maeGC_Producto", "maeGC_Marca",
        "maeGC_ProductoEquiv",
        "ufnMensajeError",
    ],
}

# ─────────────────────────────────────────────────────────────────────────────
# HELPERS DE CONEXIÓN
# ─────────────────────────────────────────────────────────────────────────────

def _get_credentials(pais: str) -> Tuple[str, str, str, str]:
    """
    ============================================================================
    Función         : _get_credentials
    Descripción     : Resuelve credenciales SQL Server para el país indicado
                      leyendo paises_config.json + variables de entorno (.env).
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : paises_config.json, .env
    Ingesta         : pais (str) — CHILE | COLOMBIA | ECUADOR | PERU
    Devolución      : Tuple[server, database, user, password]
    Uso             : server, db, user, pwd = _get_credentials("CHILE")
    ============================================================================
    """
    cfg      = PAISES_CONFIG[pais]["sql"]
    server   = cfg["server"]
    database = cfg["db"]
    user     = os.getenv(cfg.get("user_env",     f"MSSQL_{pais}_USER"), "")
    password = os.getenv(cfg.get("password_env", f"MSSQL_{pais}_PASSWORD"), "")
    return server, database, user, password


def _connect(pais: str) -> Tuple[Optional[Any], str, Optional[str]]:
    """
    ============================================================================
    Función         : _connect
    Descripción     : Conecta a SQL Server usando pymssql (primario) o pyodbc
                      (fallback). Timeout de login: 15 s.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : SQL Server via VPN (pymssql / pyodbc)
    Ingesta         : pais (str)
    Devolución      : Tuple[conn, driver_name, error_msg|None]
    Uso             : conn, drv, err = _connect("CHILE")
    ============================================================================
    """
    server, database, user, password = _get_credentials(pais)

    if PYMSSQL_OK:
        import pymssql  # noqa: PLC0415
        try:
            conn = pymssql.connect(
                server=server, user=user, password=password,
                database=database, login_timeout=15, timeout=30,
            )
            return conn, "pymssql", None
        except Exception as exc:
            log.warning(f"[pymssql] {pais}: {exc}")

    if PYODBC_OK:
        import pyodbc  # noqa: PLC0415
        try:
            cs = (
                "DRIVER={ODBC Driver 18 for SQL Server};"
                f"SERVER={server};DATABASE={database};"
                f"UID={user};PWD={password};"
                "Encrypt=yes;TrustServerCertificate=yes;"
                "Connection Timeout=15;"
            )
            conn = pyodbc.connect(cs, timeout=30)
            return conn, "pyodbc", None
        except Exception as exc:
            return None, "", f"pyodbc: {exc}"

    return None, "", "Sin drivers disponibles (pymssql / pyodbc)"


# ─────────────────────────────────────────────────────────────────────────────
# QUERIES DE VALIDACIÓN  (case-insensitive via UPPER)
# ─────────────────────────────────────────────────────────────────────────────

_Q_TABLAS = """
SELECT
    SCHEMA_NAME(schema_id) AS esquema,
    name                   AS nombre,
    create_date,
    modify_date,
    (SELECT SUM(row_count)
     FROM   sys.dm_db_partition_stats p
     WHERE  p.object_id = o.object_id
       AND  p.index_id  IN (0,1)) AS filas_aprox
FROM   sys.objects o
WHERE  type = 'U'
  AND  UPPER(name) = UPPER(%(nombre)s)
"""

_Q_VISTAS = """
SELECT SCHEMA_NAME(schema_id) AS esquema, name AS nombre, create_date
FROM   sys.views
WHERE  UPPER(name) = UPPER(%(nombre)s)
"""

_Q_FUNCS = """
SELECT SCHEMA_NAME(schema_id) AS esquema, name AS nombre, type_desc, create_date
FROM   sys.objects
WHERE  type IN ('FN','TF','IF','FS','FT')
  AND  UPPER(name) = UPPER(%(nombre)s)
"""

_Q_COLLATION = """
SELECT SERVERPROPERTY('Collation') AS collation,
       SERVERPROPERTY('ProductVersion') AS version,
       SERVERPROPERTY('Edition') AS edition
"""

# Verifica si una tabla contiene exactamente la columna 'fUsuarioReg'
# (comparación case-insensitive via UPPER, compatible con cualquier collation)
_Q_COLUMNA = """
SELECT c.name          AS columna,
       t.name          AS tipo_dato,
       c.max_length,
       c.is_nullable
FROM   sys.columns c
JOIN   sys.objects o  ON o.object_id = c.object_id
JOIN   sys.types   t  ON t.user_type_id = c.user_type_id
WHERE  o.type = 'U'
  AND  UPPER(o.name)    = UPPER(%(tabla)s)
  AND  UPPER(c.name)    = UPPER('fUsuarioReg')
"""


def _run_check(cur: Any, query: str, nombre: str, driver: str) -> List[Dict]:
    """
    ============================================================================
    Función         : _run_check
    Descripción     : Ejecuta query parametrizado (pymssql = %s, pyodbc = ?)
                      y devuelve lista de dicts con los resultados.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : Cursor SQL Server activo
    Ingesta         : cur (cursor), query (str), nombre (str), driver (str)
    Devolución      : List[Dict] con filas
    Uso             : rows = _run_check(cur, _Q_TABLAS, "RM00101", "pymssql")
    ============================================================================
    """
    if driver == "pyodbc":
        q_adapted = query.replace("%(nombre)s", "?").replace("%(tabla)s", "?")
        cur.execute(q_adapted, (nombre,))
    else:
        cur.execute(query, {"nombre": nombre, "tabla": nombre})
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def _check_columna(cur: Any, tabla: str, driver: str) -> bool:
    """
    ============================================================================
    Función         : _check_columna
    Descripción     : Verifica si la tabla tiene la columna 'fUsuarioReg'
                      usando sys.columns (case-insensitive via UPPER).
                      Retorna True si existe, False si no.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : Cursor SQL Server activo
    Ingesta         : cur (cursor), tabla (str), driver (str)
    Devolución      : bool
    Uso             : tiene = _check_columna(cur, "RM00101", "pymssql")
    ============================================================================
    """
    try:
        if driver == "pyodbc":
            q = _Q_COLUMNA.replace("%(tabla)s", "?")
            cur.execute(q, (tabla,))
        else:
            cur.execute(_Q_COLUMNA, {"tabla": tabla})
        return len(cur.fetchall()) > 0
    except Exception:
        return False


# ─────────────────────────────────────────────────────────────────────────────
# DATACLASS-LIKE RESULT
# ─────────────────────────────────────────────────────────────────────────────

class ObjResult:
    """Resultado de verificación de un objeto SQL."""
    __slots__ = ("nombre", "tipo", "existe", "esquema", "filas_aprox",
                 "create_date", "extra", "tiene_fusuarioreg")

    def __init__(self, nombre: str, tipo: str):
        self.nombre:     str            = nombre
        self.tipo:       str            = tipo      # TABLA | VISTA | FUNCION
        self.existe:     bool           = False
        self.esquema:    str            = ""
        self.filas_aprox: Optional[int] = None
        self.create_date: str           = ""
        self.extra:      str            = ""
        # None = no aplica (vistas/funciones o tabla ausente)
        # True = columna fUsuarioReg presente
        # False = columna fUsuarioReg AUSENTE
        self.tiene_fusuarioreg: Optional[bool] = None

    @property
    def badge(self) -> str:
        return "✅ OK" if self.existe else "❌ FALTA"


class PaisResult:
    """Resultado completo de auditoría para un país."""
    def __init__(self, pais: str):
        self.pais:     str              = pais
        self.ok:       bool             = False
        self.driver:   str              = ""
        self.server:   str              = ""
        self.database: str              = ""
        self.version:  str              = ""
        self.collation:str              = ""
        self.error:    Optional[str]    = None
        self.elapsed_s: float           = 0.0
        self.objetos:  List[ObjResult]  = []

    @property
    def total(self) -> int:
        return len(self.objetos)

    @property
    def presentes(self) -> int:
        return sum(1 for o in self.objetos if o.existe)

    @property
    def tablas_con_fusuarioreg(self) -> int:
        """Tablas existentes que SÍ tienen la columna fUsuarioReg."""
        return sum(1 for o in self.objetos
                   if o.tipo == "TABLA" and o.existe and o.tiene_fusuarioreg is True)

    @property
    def tablas_sin_fusuarioreg(self) -> int:
        """Tablas existentes que NO tienen la columna fUsuarioReg."""
        return sum(1 for o in self.objetos
                   if o.tipo == "TABLA" and o.existe and o.tiene_fusuarioreg is False)

    @property
    def tablas_existentes(self) -> int:
        return sum(1 for o in self.objetos if o.tipo == "TABLA" and o.existe)

    @property
    def faltantes(self) -> int:
        return self.total - self.presentes

    @property
    def pct(self) -> Decimal:
        """Porcentaje de cobertura — Decimal para evitar error de punto flotante."""
        if not self.total:
            return Decimal("0.00")
        return (
            Decimal(self.presentes) / Decimal(self.total) * Decimal("100")
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def sp_status(self) -> Dict[str, Dict]:
        """
        ========================================================================
        Función         : sp_status
        Descripción     : Evalúa cada SP contra los objetos auditados.
                          Devuelve dict {sp_name: {listo, faltantes: [...]}}
        Fecha           : 2026-02-25
        Versión         : 1.0.0
        Lenguaje        : Python 3.10+
        Conexiones      : None (proceso en memoria)
        Ingesta         : self (PaisResult con objetos auditados)
        Devolución      : Dict[str, Dict[str, Any]]
        ========================================================================
        """
        existentes_upper = {o.nombre.upper() for o in self.objetos if o.existe}
        resultado = {}
        for sp_name, deps in SP_DEPENDENCIAS.items():
            faltantes = [d for d in deps if d.upper() not in existentes_upper]
            resultado[sp_name] = {
                "listo":     len(faltantes) == 0,
                "faltantes": faltantes,
                "total_dep": len(deps),
                "ok_dep":    len(deps) - len(faltantes),
            }
        return resultado


# ─────────────────────────────────────────────────────────────────────────────
# AUDITORÍA PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

def auditar_pais(pais: str) -> PaisResult:
    """
    ============================================================================
    Función         : auditar_pais
    Descripción     : Conecta al SQL Server del país, verifica existencia de
                      las 25 tablas, 2 vistas y 1 función requeridas.
                      Registra conteos de filas y fechas de creación.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : SQL Server (pymssql/pyodbc) via VPN
    Ingesta         : pais (str) — CHILE | COLOMBIA | ECUADOR | PERU
    Devolución      : PaisResult con todos los resultados
    Uso             : result = auditar_pais("CHILE")
    ============================================================================
    """
    t0 = time.perf_counter()
    result = PaisResult(pais)
    server, database, _, _ = _get_credentials(pais)
    result.server   = server
    result.database = database

    log.info(f"  ┌── {pais}: conectando a {server}/{database} …")
    conn, driver, err = _connect(pais)
    result.elapsed_s = time.perf_counter() - t0

    if err or conn is None:
        result.error = err or "Conexión fallida"
        log.error(f"  └── {pais}: ERROR — {result.error}")
        # Marcar todos como faltantes
        for nombre in TABLAS_REQUERIDAS:
            o = ObjResult(nombre, "TABLA")
            result.objetos.append(o)
        for nombre in VISTAS_REQUERIDAS:
            o = ObjResult(nombre, "VISTA")
            result.objetos.append(o)
        for nombre in FUNCIONES_REQUERIDAS:
            o = ObjResult(nombre, "FUNCION")
            result.objetos.append(o)
        return result

    result.ok     = True
    result.driver = driver

    try:
        cur = conn.cursor()

        # ── Info de servidor ─────────────────────────────────────────────────
        try:
            if driver == "pyodbc":
                cur.execute(_Q_COLLATION.replace("%(nombre)s", "?"))
            else:
                cur.execute(_Q_COLLATION)
            info_row = cur.fetchone()
            if info_row:
                row_dict = dict(zip([d[0] for d in cur.description], info_row))
                result.collation = str(row_dict.get("collation", ""))
                result.version   = str(row_dict.get("version",   ""))
        except Exception as exc_info:
            log.warning(f"  │   {pais} info servidor: {exc_info}")

        # ── Verificar TABLAS ─────────────────────────────────────────────────
        for nombre in TABLAS_REQUERIDAS:
            o = ObjResult(nombre, "TABLA")
            try:
                rows = _run_check(cur, _Q_TABLAS, nombre, driver)
                if rows:
                    o.existe       = True
                    o.esquema      = rows[0].get("esquema", "")
                    raw_filas      = rows[0].get("filas_aprox")
                    o.filas_aprox  = int(raw_filas) if raw_filas is not None else None
                    cd = rows[0].get("create_date")
                    o.create_date  = str(cd)[:10] if cd else ""
                    # Verificar columna fUsuarioReg solo si la tabla existe
                    o.tiene_fusuarioreg = _check_columna(cur, nombre, driver)
            except Exception as exc_t:
                o.extra = str(exc_t)[:80]
            result.objetos.append(o)

        # ── Verificar VISTAS ──────────────────────────────────────────────────
        for nombre in VISTAS_REQUERIDAS:
            o = ObjResult(nombre, "VISTA")
            try:
                rows = _run_check(cur, _Q_VISTAS, nombre, driver)
                if rows:
                    o.existe      = True
                    o.esquema     = rows[0].get("esquema", "")
                    cd = rows[0].get("create_date")
                    o.create_date = str(cd)[:10] if cd else ""
            except Exception as exc_v:
                o.extra = str(exc_v)[:80]
            result.objetos.append(o)

        # ── Verificar FUNCIONES ───────────────────────────────────────────────
        for nombre in FUNCIONES_REQUERIDAS:
            o = ObjResult(nombre, "FUNCION")
            try:
                rows = _run_check(cur, _Q_FUNCS, nombre, driver)
                if rows:
                    o.existe      = True
                    o.esquema     = rows[0].get("esquema", "")
                    cd = rows[0].get("create_date")
                    o.create_date = str(cd)[:10] if cd else ""
                    o.extra       = rows[0].get("type_desc", "")
            except Exception as exc_f:
                o.extra = str(exc_f)[:80]
            result.objetos.append(o)

        cur.close()

    except Exception as exc_gen:
        result.error = f"Error en auditoría: {exc_gen}"
        log.error(f"  │   {pais}: {result.error}")
    finally:
        try:
            conn.close()
        except Exception:
            pass

    result.elapsed_s = time.perf_counter() - t0
    log.info(
        f"  └── {pais}: {result.presentes}/{result.total} OK "
        f"({int(result.pct.quantize(Decimal('1'), rounding=ROUND_HALF_UP))}%)"
        f" [{result.elapsed_s:.1f}s] [{driver}]"
    )
    return result


# ─────────────────────────────────────────────────────────────────────────────
# GENERADORES DE REPORTE
# ─────────────────────────────────────────────────────────────────────────────

def _badge_html(existe: bool) -> str:
    """Devuelve badge HTML coloreado según estado."""
    if existe:
        return "<span class='badge ok'>✓ OK</span>"
    return "<span class='badge falta'>✗ FALTA</span>"


def _sp_badge_html(listo: bool, n_faltantes: int) -> str:
    if listo:
        return "<span class='badge ok'>✓ LISTO</span>"
    return f"<span class='badge falta'>⚠ {n_faltantes} FALTANTE{'S' if n_faltantes>1 else ''}</span>"


def generar_html(resultados: List[PaisResult], ts: str) -> str:
    """
    ============================================================================
    Función         : generar_html
    Descripción     : Genera dashboard HTML completo con estética SKILL.MD
                      (fondo gris oscuro, acentos celeste, Space Grotesk).
                      Incluye: métricas globales, checklist por país,
                      matriz objetos×países, trazabilidad SP×objetos
                      y alertas de collation.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : None (render HTML en memoria)
    Ingesta         : resultados (List[PaisResult]), ts (str timestamp)
    Devolución      : str HTML completo
    Uso             : html = generar_html(resultados, "2026-02-25_14-30-00")
    ============================================================================
    """
    # ── CSS / Fuentes ──────────────────────────────────────────────────────
    css = """
    @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@300;400;500;600;700&family=Space+Mono:wght@400;700&display=swap');

    :root {
        --bg0:    #0d1117;
        --bg1:    #161b22;
        --bg2:    #1c2333;
        --bg3:    #21262d;
        --cyan:   #58d7f7;
        --cyan2:  #38bdf8;
        --cyan3:  #0ea5e9;
        --green:  #3fb950;
        --red:    #f85149;
        --yellow: #d29922;
        --text0:  #e6edf3;
        --text1:  #8b949e;
        --text2:  #6e7681;
        --border: #30363d;
        --font:   'Space Grotesk', system-ui, sans-serif;
        --mono:   'Space Mono', monospace;
        --radius: 8px;
        --shadow: 0 4px 24px rgba(0,0,0,.4);
    }
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    body {
        background: var(--bg0);
        color: var(--text0);
        font-family: var(--font);
        font-size: 14px;
        line-height: 1.6;
        padding: 32px 24px;
    }
    a { color: var(--cyan2); text-decoration: none; }

    /* ── Header ── */
    .hdr {
        border-left: 4px solid var(--cyan);
        padding: 0 0 0 20px;
        margin-bottom: 36px;
    }
    .hdr h1 {
        font-size: 2rem; font-weight: 700;
        background: linear-gradient(90deg, var(--cyan) 0%, var(--cyan3) 100%);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
        letter-spacing: -.02em;
    }
    .hdr .sub { color: var(--text1); font-size:0.85rem; margin-top:4px; }
    .hdr .ts  { font-family: var(--mono); font-size:0.72rem;
                color: var(--cyan2); margin-top:2px; }

    /* ── Cards row ── */
    .cards { display:flex; gap:16px; flex-wrap:wrap; margin-bottom:32px; }
    .card {
        background: var(--bg1);
        border: 1px solid var(--border);
        border-radius: var(--radius);
        padding: 18px 22px;
        min-width: 160px;
        flex: 1;
        box-shadow: var(--shadow);
        transition: border-color .2s;
    }
    .card:hover { border-color: var(--cyan2); }
    .card .val {
        font-size: 2.4rem; font-weight: 700; line-height:1;
        background: linear-gradient(135deg, var(--cyan) 0%, var(--cyan3) 100%);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    }
    .card .lbl { color: var(--text1); font-size:0.78rem;
                 text-transform:uppercase; letter-spacing:.06em; margin-top:6px; }
    .card.warn .val { -webkit-text-fill-color: var(--yellow); }
    .card.err  .val { -webkit-text-fill-color: var(--red); }
    .card.good .val { -webkit-text-fill-color: var(--green); }

    /* ── Section titles ── */
    h2 {
        font-size: 1.05rem; font-weight:600;
        color: var(--text0);
        border-bottom: 1px solid var(--border);
        padding-bottom: 8px; margin: 32px 0 16px;
        display:flex; align-items:center; gap:8px;
    }
    h2 .ico { font-size:1.1rem; }
    h3 {
        font-size:0.92rem; font-weight:600;
        color: var(--cyan2); margin-bottom:10px;
    }

    /* ── Badges ── */
    .badge {
        display:inline-block; padding:2px 9px;
        border-radius:20px; font-size:0.72rem; font-weight:600;
        font-family: var(--mono); letter-spacing:.03em;
        white-space:nowrap;
    }
    .badge.ok    { background:rgba(63,185,80,.15); color:var(--green);
                   border:1px solid rgba(63,185,80,.3); }
    .badge.falta { background:rgba(248,81,73,.15);  color:var(--red);
                   border:1px solid rgba(248,81,73,.3); }
    .badge.warn  { background:rgba(210,153,34,.15); color:var(--yellow);
                   border:1px solid rgba(210,153,34,.3); }
    .badge.info  { background:rgba(88,215,247,.12); color:var(--cyan2);
                   border:1px solid rgba(88,215,247,.25); }

    /* ── Progress bar ── */
    .pbar-wrap { background:var(--bg3); border-radius:4px;
                 height:6px; margin:6px 0; overflow:hidden; }
    .pbar { height:6px; border-radius:4px;
            background:linear-gradient(90deg, var(--cyan3), var(--cyan)); }

    /* ── Tables ── */
    .tbl-wrap { overflow-x:auto; border-radius: var(--radius);
                border:1px solid var(--border);
                box-shadow: var(--shadow); margin-bottom:24px; }
    table { width:100%; border-collapse:collapse; }
    thead tr { background:var(--bg3); }
    thead th {
        padding:10px 14px; text-align:left;
        font-size:0.72rem; font-weight:600;
        text-transform:uppercase; letter-spacing:.07em;
        color: var(--cyan2); border-bottom:1px solid var(--border);
        white-space:nowrap;
    }
    tbody tr { border-bottom:1px solid var(--border); transition:background .15s; }
    tbody tr:last-child { border-bottom:none; }
    tbody tr:hover { background:var(--bg2); }
    tbody td { padding:8px 14px; font-size:0.83rem; vertical-align:middle; }
    td.mono { font-family:var(--mono); font-size:0.78rem; color:var(--cyan2); }
    td.dim  { color:var(--text1); font-size:0.78rem; }

    /* ── País section ── */
    .pais-section {
        background:var(--bg1);
        border:1px solid var(--border);
        border-radius: var(--radius);
        padding:24px; margin-bottom:24px;
        box-shadow: var(--shadow);
    }
    .pais-hdr {
        display:flex; justify-content:space-between; align-items:center;
        flex-wrap:wrap; gap:12px; margin-bottom:16px;
    }
    .pais-title { font-size:1rem; font-weight:700; color:var(--text0); }
    .pais-meta  { font-size:0.72rem; color:var(--text1); font-family:var(--mono); }
    .pais-stats { display:flex; gap:12px; flex-wrap:wrap; margin-bottom:16px; }
    .stat {
        background:var(--bg3); border:1px solid var(--border);
        border-radius:6px; padding:8px 14px;
    }
    .stat .s-val { font-weight:700; font-size:1.1rem; }
    .stat .s-lbl { font-size:0.68rem; color:var(--text1);
                   text-transform:uppercase; letter-spacing:.05em; }

    /* ── Matrix ── */
    .mx-wrap  { overflow-x:auto; margin-bottom:24px; }
    .mx-table { border-collapse:collapse; font-size:0.73rem; }
    .mx-table th, .mx-table td { padding:5px 10px; border:1px solid var(--border); }
    .mx-table thead th { background:var(--bg3); color:var(--cyan2);
                         font-size:0.68rem; text-transform:uppercase; }
    .mx-table tbody td { text-align:center; }
    .mx-ok   { background:rgba(63,185,80,.12);  color:var(--green); font-weight:600; }
    .mx-falt { background:rgba(248,81,73,.12);   color:var(--red);  font-weight:600; }
    .mx-err  { background:rgba(210,153,34,.12);  color:var(--yellow); }
    .mx-obj  { text-align:left !important; font-family:var(--mono);
               font-size:0.72rem; color:var(--text0);
               background:var(--bg2) !important; }

    /* ── SP trazabilidad ── */
    .sp-grid {
        display:grid; grid-template-columns:repeat(auto-fill, minmax(340px, 1fr));
        gap:14px; margin-bottom:24px;
    }
    .sp-card {
        background:var(--bg2); border:1px solid var(--border);
        border-radius: var(--radius); padding:14px 16px;
        transition: border-color .2s;
    }
    .sp-card.listo { border-left:3px solid var(--green); }
    .sp-card.bloq  { border-left:3px solid var(--red); }
    .sp-card:hover { border-color:var(--cyan2); }
    .sp-name { font-family:var(--mono); font-size:0.78rem;
               color:var(--cyan); font-weight:700; margin-bottom:6px; }
    .sp-falt { color:var(--red); font-size:0.72rem;
               font-family:var(--mono); margin-top:4px; }

    /* ── Collation alert ── */
    .alert {
        background:rgba(210,153,34,.10);
        border:1px solid rgba(210,153,34,.3);
        border-radius: var(--radius);
        padding:12px 16px; margin-bottom:20px;
        font-size:0.82rem; color:var(--yellow);
    }
    .alert strong { color:var(--yellow); }

    /* ── Footer ── */
    footer {
        margin-top:40px; padding-top:16px;
        border-top:1px solid var(--border);
        color:var(--text2); font-size:0.72rem;
        font-family:var(--mono); text-align:center;
    }
    """

    # ── Calcular totales globales ────────────────────────────────────────
    total_paises   = len(resultados)
    total_objetos  = (len(TABLAS_REQUERIDAS) + len(VISTAS_REQUERIDAS)
                      + len(FUNCIONES_REQUERIDAS))
    paises_ok      = sum(1 for r in resultados if r.faltantes == 0 and r.ok)
    paises_parcial = sum(1 for r in resultados if 0 < r.faltantes <= 5 and r.ok)
    paises_critico = sum(1 for r in resultados if (r.faltantes > 5 or not r.ok))

    # tarjeta "estados" principal
    global_card_cls = "good" if paises_ok == total_paises else (
        "warn" if paises_parcial > 0 else "err"
    )

    def _fmt_pct(pct: Decimal) -> str:
        """Formatea Decimal como porcentaje entero sin error de redondeo."""
        return f"{int(pct.quantize(Decimal('1'), rounding=ROUND_HALF_UP))}%"

    # ── Inicio HTML ─────────────────────────────────────────────────────
    html_parts: List[str] = [
        f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Auditoría SP — GENOMMA LAB {ts}</title>
<style>{css}</style>
</head>
<body>
<div class="hdr">
  <h1>❄ Auditoría de Dependencias SP</h1>
  <p class="sub">GENOMMA LAB · Stored Procedures SQL Server · Validación pre-despliegue</p>
  <p class="ts">Ejecutado: {ts.replace('_', ' ')} &nbsp;|&nbsp;
     Objetos auditados: {total_objetos} (tablas: {len(TABLAS_REQUERIDAS)},
     vistas: {len(VISTAS_REQUERIDAS)}, funciones: {len(FUNCIONES_REQUERIDAS)}) &nbsp;|&nbsp;
     SPs: {len(SP_DEPENDENCIAS)}</p>
</div>

<!-- ── Métricas globales ── -->
<div class="cards">
  <div class="card {global_card_cls}">
    <div class="val">{paises_ok}/{total_paises}</div>
    <div class="lbl">Países 100% listos</div>
  </div>
  <div class="card warn">
    <div class="val">{paises_parcial}</div>
    <div class="lbl">Parcial (≤5 faltantes)</div>
  </div>
  <div class="card err">
    <div class="val">{paises_critico}</div>
    <div class="lbl">Crítico / Sin conexión</div>
  </div>
  <div class="card">
    <div class="val">{total_objetos}</div>
    <div class="lbl">Objetos por país</div>
  </div>
  <div class="card">
    <div class="val">{len(SP_DEPENDENCIAS)}</div>
    <div class="lbl">Stored Procedures</div>
  </div>
</div>
""",
    ]

    # ── Alerta collation ────────────────────────────────────────────────
    cs_sensibles = [r for r in resultados if r.collation and "CI" not in r.collation.upper()]
    if cs_sensibles:
        lista_cs = ", ".join(f"<b>{r.pais}</b> ({r.collation})" for r in cs_sensibles)
        html_parts.append(f"""
<div class="alert">
  <strong>⚠ Alerta: Collation Case-Sensitive detectada →</strong> {lista_cs}<br>
  Los SP y este script realizan comparación UPPER(); en runtime los SP compararán
  literales con la collation del servidor. Verifique que los nombres de objetos
  dentro de los SP coincidan <em>exactamente</em> (inc. mayúsculas).
</div>
""")

    # ── Sección por país ──────────────────────────────────────────────────
    html_parts.append('<h2><span class="ico">🌎</span> Detalle por País</h2>')

    for r in resultados:
        # Barra de progreso color
        _pct_int = int(r.pct.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        pbar_color = (
            "var(--green)"  if _pct_int == 100 else
            "var(--yellow)" if _pct_int >= 80  else
            "var(--red)"
        )
        pbar_style = f"width:{_pct_int}%; background:{pbar_color};"

        if not r.ok:
            conn_badge = f"<span class='badge falta'>SIN CONEXIÓN</span>"
        else:
            conn_badge = f"<span class='badge info'>{r.driver}</span>"

        html_parts.append(f"""
<div class="pais-section">
  <div class="pais-hdr">
    <span class="pais-title">🏳 {r.pais}</span>
    <span class="pais-meta">
      {conn_badge}
      {f"<span class='badge info'>{r.version}</span>" if r.version else ""}
      &nbsp; {r.server} → <b>{r.database}</b>
      &nbsp; ⏱ {r.elapsed_s:.1f}s
    </span>
  </div>
""")

        if r.error and not r.ok:
            html_parts.append(f"<p style='color:var(--red);font-size:0.82rem;margin-bottom:12px'>⛔ {r.error}</p>")

        # Stats + barra
        html_parts.append(f"""
  <div class="pais-stats">
    <div class="stat">
      <div class="s-val" style="color:var(--green)">{r.presentes}</div>
      <div class="s-lbl">Presentes</div>
    </div>
    <div class="stat">
      <div class="s-val" style="color:var(--red)">{r.faltantes}</div>
      <div class="s-lbl">Faltantes</div>
    </div>
    <div class="stat">
      <div class="s-val">{_fmt_pct(r.pct)}</div>
      <div class="s-lbl">Cobertura</div>
    </div>
    {f"<div class='stat'><div class='s-val' style='font-size:0.75rem;color:var(--text1)'>{r.collation}</div><div class='s-lbl'>Collation</div></div>" if r.collation else ""}
  </div>
  <div class="pbar-wrap"><div class="pbar" style="{pbar_style}"></div></div>
""")

        # — Stats fUsuarioReg para este país
        _con_col  = r.tablas_con_fusuarioreg
        _sin_col  = r.tablas_sin_fusuarioreg
        _tot_tab  = r.tablas_existentes
        _pct_col  = (
            int((Decimal(_con_col) / Decimal(_tot_tab) * Decimal("100"))
                .quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            if _tot_tab else 0
        )
        html_parts.append(f"""
  <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px">
    <div class="stat">
      <div class="s-val" style="color:var(--green)">{_con_col}/{_tot_tab}</div>
      <div class="s-lbl">con fUsuarioReg</div>
    </div>
    <div class="stat">
      <div class="s-val" style="color:{'var(--red)' if _sin_col else 'var(--green)'}">{_sin_col}</div>
      <div class="s-lbl">sin fUsuarioReg</div>
    </div>
    <div class="stat">
      <div class="s-val">{_pct_col}%</div>
      <div class="s-lbl">cobertura col.</div>
    </div>
  </div>
""")

        # Tabla de objetos
        html_parts.append("""
  <div class="tbl-wrap">
  <table>
    <thead><tr>
      <th>#</th><th>Objeto</th><th>Tipo</th>
      <th>Estado</th><th>fUsuarioReg</th><th>Esquema</th>
      <th>Filas (aprox.)</th><th>Creado</th>
    </tr></thead>
    <tbody>
""")
        for idx, o in enumerate(r.objetos, 1):
            filas_txt = (f"{o.filas_aprox:,}" if o.filas_aprox is not None
                         else "—") if o.tipo == "TABLA" else "N/A"
            if o.tipo == "TABLA" and o.existe:
                if o.tiene_fusuarioreg is True:
                    col_badge = "<span class='badge ok'>✓ SÍ</span>"
                elif o.tiene_fusuarioreg is False:
                    col_badge = "<span class='badge falta'>✗ NO</span>"
                else:
                    col_badge = "<span style='color:var(--text2)'>—</span>"
            else:
                col_badge = "<span style='color:var(--text2)'>N/A</span>"
            html_parts.append(f"""
      <tr>
        <td class="dim">{idx}</td>
        <td class="mono">{o.nombre}</td>
        <td><span class="badge info">{o.tipo}</span></td>
        <td>{_badge_html(o.existe)}</td>
        <td style="text-align:center">{col_badge}</td>
        <td class="dim">{o.esquema or '—'}</td>
        <td class="dim">{filas_txt}</td>
        <td class="dim">{o.create_date or '—'}</td>
      </tr>
""")
        html_parts.append("    </tbody></table></div>")

        # SP trazabilidad para este país
        sp_stat = r.sp_status()
        total_sp  = len(sp_stat)
        listos_sp = sum(1 for v in sp_stat.values() if v["listo"])

        html_parts.append(f"""
  <h3>🛠 Stored Procedures: {listos_sp}/{total_sp} listos</h3>
  <div class="sp-grid">
""")
        for sp_name, info in sp_stat.items():
            cls   = "listo" if info["listo"] else "bloq"
            badge = _sp_badge_html(info["listo"], len(info["faltantes"]))
            falt_html = ""
            if info["faltantes"]:
                items = " ".join(
                    f"<span class='sp-falt'>{f}</span>"
                    for f in info["faltantes"]
                )
                falt_html = f"<div style='margin-top:6px'>Faltantes: {items}</div>"
            bar_pct = (
                (Decimal(info["ok_dep"]) / Decimal(info["total_dep"])
                 * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if info["total_dep"] else Decimal("0.00")
            )
            html_parts.append(f"""
    <div class="sp-card {cls}">
      <div class="sp-name">{sp_name}</div>
      {badge} &nbsp; <span class="dim" style="font-size:0.72rem">{info["ok_dep"]}/{info["total_dep"]} dep.</span>
      <div class="pbar-wrap" style="margin-top:6px">
        <div class="pbar" style="width:{int(bar_pct.quantize(Decimal('1'), rounding=ROUND_HALF_UP))}%; background:{'var(--green)' if info['listo'] else 'var(--red)'}"></div>
      </div>
      {falt_html}
    </div>
""")
        html_parts.append("  </div>")  # sp-grid
        html_parts.append("</div>")    # pais-section

    # ── Matriz global objetos × países ────────────────────────────────────
    html_parts.append('<h2><span class="ico">🗺</span> Matriz Global: Objetos × Países</h2>')
    html_parts.append('<div class="mx-wrap"><table class="mx-table"><thead><tr>')
    html_parts.append('<th style="text-align:left">Objeto</th><th>Tipo</th>')
    for r in resultados:
        html_parts.append(f"<th>{r.pais}</th>")
    html_parts.append("</tr></thead><tbody>")

    # agrupar todos los objetos en orden canónico
    todos_objs: List[Tuple[str, str]] = (
        [(n, "TABLA") for n in TABLAS_REQUERIDAS]
        + [(n, "VISTA") for n in VISTAS_REQUERIDAS]
        + [(n, "FUNCION") for n in FUNCIONES_REQUERIDAS]
    )
    for nombre, tipo in todos_objs:
        html_parts.append(f'<tr><td class="mx-obj">{nombre}</td>')
        html_parts.append(f'<td style="text-align:center;color:var(--text1);font-size:0.72rem">{tipo}</td>')
        for res in resultados:
            obj_map = {o.nombre.upper(): o for o in res.objetos}
            obj = obj_map.get(nombre.upper())
            if obj is None:
                html_parts.append('<td class="mx-err">—</td>')
            elif obj.existe:
                html_parts.append('<td class="mx-ok">✓</td>')
            else:
                html_parts.append('<td class="mx-falt">✗</td>')
        html_parts.append("</tr>")

    html_parts.append("</tbody></table></div>")

    # ── SP × países (resumen) ─────────────────────────────────────────────
    html_parts.append('<h2><span class="ico">📋</span> Resumen SP × Países</h2>')
    html_parts.append('<div class="tbl-wrap"><table><thead><tr>')
    html_parts.append('<th>Stored Procedure</th><th>Dependencias</th>')
    for r in resultados:
        html_parts.append(f"<th>{r.pais}</th>")
    html_parts.append("</tr></thead><tbody>")

    for sp_name, deps in SP_DEPENDENCIAS.items():
        html_parts.append(f"<tr><td class='mono'>{sp_name}</td>")
        html_parts.append(f"<td class='dim'>{len(deps)}</td>")
        for res in resultados:
            sp_s = res.sp_status().get(sp_name, {})
            listo = sp_s.get("listo", False)
            n_f   = len(sp_s.get("faltantes", []))
            if listo:
                html_parts.append(f"<td class='mx-ok'>✓</td>")
            else:
                html_parts.append(f"<td class='mx-falt'>✗ {n_f}</td>")
        html_parts.append("</tr>")

    html_parts.append("</tbody></table></div>")

    # ── Footer ────────────────────────────────────────────────────────────
    html_parts.append(f"""
<footer>
  GENOMMA LAB LATAM Data Platform &nbsp;·&nbsp;
  Auditor investiga.py v1.0.0 &nbsp;·&nbsp;
  Generado: {ts.replace('_', ' ')} &nbsp;·&nbsp;
  Python {sys.version.split()[0]}
</footer>
</body>
</html>
""")

    return "\n".join(html_parts)


def generar_csv(resultados: List[PaisResult]) -> str:
    """
    ============================================================================
    Función         : generar_csv
    Descripción     : Genera contenido CSV con la matriz objetos×países
                      (OK / FALTA / SIN_CONN) y estado por SP.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : None
    Ingesta         : resultados (List[PaisResult])
    Devolución      : str CSV sin BOM
    Uso             : csv_str = generar_csv(resultados)
    ============================================================================
    """
    import io
    buf = io.StringIO()
    w   = csv.writer(buf)

    # -- Cabecera objetos
    w.writerow(["SECCION", "OBJETO", "TIPO"] + [r.pais for r in resultados])

    todos_objs: List[Tuple[str, str]] = (
        [(n, "TABLA") for n in TABLAS_REQUERIDAS]
        + [(n, "VISTA") for n in VISTAS_REQUERIDAS]
        + [(n, "FUNCION") for n in FUNCIONES_REQUERIDAS]
    )
    for nombre, tipo in todos_objs:
        fila = ["OBJETO", nombre, tipo]
        for res in resultados:
            if not res.ok:
                fila.append("SIN_CONN")
            else:
                obj_map = {o.nombre.upper(): o for o in res.objetos}
                obj = obj_map.get(nombre.upper())
                fila.append("OK" if (obj and obj.existe) else "FALTA")
        w.writerow(fila)

    # -- Separador + SP
    w.writerow([])
    w.writerow(["SECCION", "SP", "DEPS_TOTAL"] + [r.pais for r in resultados])
    for sp_name, deps in SP_DEPENDENCIAS.items():
        fila = ["SP", sp_name, str(len(deps))]
        for res in resultados:
            if not res.ok:
                fila.append("SIN_CONN")
            else:
                sp_s = res.sp_status().get(sp_name, {})
                fila.append("LISTO" if sp_s.get("listo") else f"FALTA_{len(sp_s.get('faltantes',[]))}")
        w.writerow(fila)

    # -- Metadata por país
    w.writerow([])
    w.writerow(["META_PAIS", "PAIS", "SERVER", "DATABASE", "DRIVER",
                "VERSION", "COLLATION", "PRESENTES", "FALTANTES", "PCT", "ELAPSED_S", "ERROR"])
    for res in resultados:
        w.writerow([
            "META", res.pais, res.server, res.database,
            res.driver, res.version, res.collation,
            res.presentes, res.faltantes,
            # Decimal → str con punto fijo para evitar notación científica
            str(res.pct.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)),
            f"{res.elapsed_s:.2f}",
            res.error or "",
        ])

    return buf.getvalue()


def generar_txt(res: PaisResult, ts: str) -> str:
    """
    ============================================================================
    Función         : generar_txt
    Descripción     : Genera checklist TXT ultra-detallado para un país.
                      Incluye: info de servidor, checklist objetos, estado SP,
                      alertas de collation.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : None
    Ingesta         : res (PaisResult), ts (str timestamp)
    Devolución      : str texto plano
    Uso             : txt = generar_txt(res, "2026-02-25_14-30-00")
    ============================================================================
    """
    SEP = "=" * 76
    sep = "-" * 76
    lines: List[str] = [
        SEP,
        f"  AUDITORÍA DE DEPENDENCIAS SP — {res.pais}",
        f"  GENOMMA LAB LATAM Data Platform",
        f"  Ejecutado: {ts.replace('_', ' ')}",
        SEP,
        f"  Servidor  : {res.server}",
        f"  Base datos: {res.database}",
        f"  Driver    : {res.driver or 'N/A'}",
        f"  Versión   : {res.version or 'N/A'}",
        f"  Collation : {res.collation or 'N/A'}",
        f"  Tiempo    : {res.elapsed_s:.1f}s",
        sep,
    ]

    if not res.ok:
        lines += [
            f"  ⛔ CONEXIÓN FALLIDA: {res.error}",
            SEP, "",
        ]
        return "\n".join(lines)

    _pct_int = int(res.pct.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    lines += [
        f"  Cobertura : {res.presentes}/{res.total} objects "
        f"({_pct_int}%)  |  Faltantes: {res.faltantes}",
        sep,
    ]

    # ── Checklist objetos ────────────────────────────────────────────────
    lines.append("")
    lines.append("  CHECKLIST DE OBJETOS")
    lines.append(sep)
    lines.append(f"  {'#':<4} {'OBJETO':<40} {'TIPO':<10} {'ESTADO':<8} {'fUsuarioReg':<13} {'ESQUEMA':<10} {'FILAS':>12}  {'CREADO'}")
    lines.append(sep)
    _con_txt = res.tablas_con_fusuarioreg
    _sin_txt = res.tablas_sin_fusuarioreg
    _tot_txt = res.tablas_existentes
    for idx, o in enumerate(res.objetos, 1):
        estado = "✅ OK   " if o.existe else "❌ FALTA"
        filas  = (f"{o.filas_aprox:>12,}" if o.filas_aprox is not None
                  else "           N/A") if o.tipo == "TABLA" else "           N/A"
        if o.tipo == "TABLA" and o.existe:
            col_txt = "✅ SÍ      " if o.tiene_fusuarioreg else "❌ NO      "
        else:
            col_txt = "N/A          "
        lines.append(
            f"  {idx:<4} {o.nombre:<40} {o.tipo:<10} {estado} "
            f"{col_txt:<13} {(o.esquema or '—'):<10} {filas}  {o.create_date or '—'}"
        )
    lines += [
        "",
        f"  fUsuarioReg: {_con_txt}/{_tot_txt} tablas la tienen — "
        + ("TODAS OK ✅" if _sin_txt == 0 else f"{_sin_txt} SIN LA COLUMNA ❌"),
    ]

    # ── SP trazabilidad ───────────────────────────────────────────────────
    sp_stat = res.sp_status()
    listos   = sum(1 for v in sp_stat.values() if v["listo"])
    lines += [
        "", sep,
        f"  TRAZABILIDAD: STORED PROCEDURES  ({listos}/{len(sp_stat)} listos)",
        sep, "",
    ]
    for sp_name, info in sp_stat.items():
        ico = "✅" if info["listo"] else "❌"
        lines.append(f"  {ico}  {sp_name}")
        lines.append(f"       Deps: {info['ok_dep']}/{info['total_dep']} presentes")
        if info["faltantes"]:
            for f in info["faltantes"]:
                lines.append(f"       ✗ FALTA: {f}")
        lines.append("")

    # ── Alertas collation ─────────────────────────────────────────────────
    if res.collation and "CI" not in res.collation.upper():
        lines += [
            sep,
            "  ⚠  ALERTA COLLATION",
            f"     La collation '{res.collation}' puede ser Case-Sensitive (CS).",
            "     Verifique que los nombres en los SP coincidan EXACTAMENTE.",
            sep,
        ]

    lines += ["", SEP, "  FIN DEL REPORTE", SEP]
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main() -> int:
    """
    ============================================================================
    Función         : main
    Descripción     : Orquesta la auditoría completa:
                      1. Conecta a cada SQL Server
                      2. Verifica 25 tablas + 2 vistas + 1 función por país
                      3. Evalúa estado de 13 Stored Procedures por país
                      4. Genera HTML dashboard, CSV matriz y TXT por país
                      Imprime resumen a consola al finalizar.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : SQL Server (pymssql/pyodbc) via VPN — 4 países LATAM
    Ingesta         : None (args via sys.argv — reservado)
    Devolución      : int código de salida (0=OK, 1=errores encontrados)
    Uso             : python investigacion/investiga.py
    ============================================================================
    """
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    print()
    print("=" * 60)
    print(" ❄  AUDITORÍA SP — GENOMMA LAB LATAM")
    print(f"    {ts.replace('_', ' ')}")
    print("=" * 60)
    print(f"  Drivers: pymssql={'✅' if PYMSSQL_OK else '❌'}  "
          f"pyodbc={'✅' if PYODBC_OK else '❌'}")
    print(f"  Países : {', '.join(PAISES)}")
    print(f"  Objetos: {len(TABLAS_REQUERIDAS)} tablas + "
          f"{len(VISTAS_REQUERIDAS)} vistas + "
          f"{len(FUNCIONES_REQUERIDAS)} funciones = "
          f"{len(TABLAS_REQUERIDAS)+len(VISTAS_REQUERIDAS)+len(FUNCIONES_REQUERIDAS)} total")
    print(f"  SPs    : {len(SP_DEPENDENCIAS)}")
    print()

    def _fmt_pct_console(pct: Decimal) -> str:
        return f"{int(pct.quantize(Decimal('1'), rounding=ROUND_HALF_UP))}%"

    # ── Auditar todos los países ─────────────────────────────────────────
    resultados: List[PaisResult] = []
    for pais in PAISES:
        log.info(f"Auditando {pais} …")
        res = auditar_pais(pais)
        resultados.append(res)

    # ── Generar HTML ──────────────────────────────────────────────────────
    html_path = INFO_DIR / f"auditoria_{ts}.html"
    html_content = generar_html(resultados, ts)
    html_path.write_text(html_content, encoding="utf-8")
    log.info(f"HTML → {html_path}")

    # ── Generar CSV ───────────────────────────────────────────────────────
    csv_path = INFO_DIR / f"matriz_{ts}.csv"
    # UTF-8 BOM (utf-8-sig) para compatibilidad con Excel en Windows
    csv_path.write_text(generar_csv(resultados), encoding="utf-8-sig")
    log.info(f"CSV  → {csv_path}")

    # ── Generar TXT por país ──────────────────────────────────────────────
    for res in resultados:
        txt_path = INFO_DIR / f"checklist_{res.pais}_{ts}.txt"
        txt_path.write_text(generar_txt(res, ts), encoding="utf-8")
        log.info(f"TXT  → {txt_path}")

    # ── Crear enlace "latest" (más reciente) ─────────────────────────────
    latest_path = INFO_DIR / "auditoria_LATEST.html"
    latest_path.write_text(html_content, encoding="utf-8")

    # ── Resumen consola ───────────────────────────────────────────────────
    print()
    print("=" * 60)
    print("  RESUMEN")
    print("=" * 60)
    print(f"  {'PAÍS':<12} {'CONN':<8} {'PRES':<6} {'FALT':<6} {'PCT':>5}  {'SPs OK':>7}  DRIVER")
    print("  " + "-" * 56)
    total_errores = 0
    for res in resultados:
        conn_icon = "✅" if res.ok else "❌"
        pct_str   = _fmt_pct_console(res.pct)
        sp_stat   = res.sp_status()
        sps_ok    = sum(1 for v in sp_stat.values() if v["listo"])
        sps_total = len(sp_stat)
        print(
            f"  {res.pais:<12} {conn_icon:<8} {res.presentes:<6} "
            f"{res.faltantes:<6} {pct_str:>5}  {sps_ok}/{sps_total:>2}     "
            f"{res.driver or 'N/A'}"
        )
        if res.faltantes > 0 or not res.ok:
            total_errores += 1

    print()
    print(f"  HTML : {html_path.name}")
    print(f"  CSV  : {csv_path.name}")
    print(f"  TXTs : 1 por país en {INFO_DIR}")
    print(f"  LIVE : {latest_path.name}")
    print()
    print("=" * 60)
    if total_errores == 0:
        print("  ✅ TODOS LOS PAÍSES TIENEN TODOS LOS OBJETOS REQUERIDOS")
    else:
        print(f"  ⚠  {total_errores} país(es) con faltantes — revisar reportes.")
    print("=" * 60)
    print()

    return 0 if total_errores == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
