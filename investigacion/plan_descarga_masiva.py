# ============================================================================
# Archivo         : plan_descarga_masiva.py
# Descripción     : Planificador de descarga masiva de tablas SQL Server → Snowflake.
#                   Conecta a los 4 países (CHILE, COLOMBIA, ECUADOR, PERU),
#                   obtiene conteos REALES de filas por tabla, clasifica en tiers
#                   de volumen (CATALOGO / MEDIA / GRANDE / MASIVA) y genera:
#                     • HTML dashboard con plan de ejecución (diseño SKILL.MD)
#                     • CSV con parámetros técnicos por tabla/país
#                     • TXT con el plan de ejecución en orden para cada país
#                   La meta es que este plan sea la fuente de verdad antes de
#                   ejecutar download_and_load_table() en masa.
# Autor           : AI Agent / Oscar Fontana
# Fecha           : 2026-02-25
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python investigacion/plan_descarga_masiva.py
#                   (Activar .venv antes: .\.venv\Scripts\Activate.ps1)
# ============================================================================
"""Planificador de descarga masiva SQL Server → Snowflake — 4 países LATAM."""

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

# ─── Precisión Decimal global (IEEE 754 / AGENTS.MD §5) ──────────────────────
getcontext().prec = 28

# ─── Rutas base ───────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
INFO_DIR = Path(__file__).parent / "info"
INFO_DIR.mkdir(parents=True, exist_ok=True)

# ─── Cargar .env ──────────────────────────────────────────────────────────────
sys.path.insert(0, str(BASE_DIR))
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
except ImportError:
    pass

# ─── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("plan_descarga")

# ─── Drivers ──────────────────────────────────────────────────────────────────
PYMSSQL_OK = importlib.util.find_spec("pymssql") is not None
PYODBC_OK  = importlib.util.find_spec("pyodbc")  is not None

# ─── Config países ────────────────────────────────────────────────────────────
_PAISES_JSON = BASE_DIR / "config" / "paises_config.json"
with open(_PAISES_JSON, encoding="utf-8") as _f:
    PAISES_CONFIG: Dict[str, Any] = json.load(_f)

PAISES = ["CHILE", "COLOMBIA", "ECUADOR", "PERU"]

# ─────────────────────────────────────────────────────────────────────────────
# INVENTARIO TABLAS — 25 tablas en su orden canónico de descarga
# (catálogos primero → transaccionales grandes al final para no saturar RAM)
# ─────────────────────────────────────────────────────────────────────────────

# Definición global de tablas: (nombre_sql, descripción_negocio)
TABLAS_INVENTARIO: List[Tuple[str, str]] = [
    # ── Catálogos GP (GP Dynamics) ─────────────────────────────────────
    ("GL00100",                      "Plan de cuentas contables"),
    ("RM00106",                      "Monedas / tipos de cambio RM"),
    ("RM40401",                      "Clases de clientes GP"),
    ("RM00201",                      "Historial crédito clientes"),
    ("RM00101",                      "Maestro de clientes GP"),
    # ── Catálogos GENOMMACARE (maeGC) ──────────────────────────────────
    ("maeGC_CFParametro",            "Parámetros de configuración GC"),
    ("maeGC_cfEstado",               "Catálogo de estados de documentos"),
    ("maeGC_cfTipoDocumento",        "Tipos de documentos"),
    ("maeGC_InvAlmacen",             "Almacenes / bodegas"),
    ("maeGC_Marca",                  "Catálogo de marcas"),
    ("maeGC_Linea",                  "Líneas de producto"),
    ("maeGC_cfConcepto",             "Conceptos de movimiento"),
    ("maeGC_Producto",               "Maestro de productos"),
    ("maeGC_ProductoEquiv",          "Equivalencias de productos"),
    ("maeGC_CfListaPrecioCab",       "Cabecera listas de precios"),
    # ── Movimientos medianos ────────────────────────────────────────────
    ("movGC_CENCOSUDDiferenciaPrecios", "Diferencias de precios CENCOSUD"),
    ("movGC_InvAlmacenXLote",        "Inventario por almacén y lote"),
    ("movGC_InvAjusteCab",           "Cabecera ajustes de inventario"),
    ("movGC_InvAjusteDet",           "Detalle ajustes de inventario"),
    ("movGC_InvAjusteLoteDet",       "Detalle ajustes de inventario por lote"),
    ("RM20101",                      "Transacciones cuentas por cobrar"),
    # ── Movimientos grandes / históricos ───────────────────────────────
    ("movGC_DocumentoxDistribucion", "Documentos por distribución"),
    ("movGC_VtDocumentoVtaCab",      "Cabecera documentos de venta"),
    ("movGC_VtDocumentoVtaDet",      "Detalle documentos de venta"),
    # ── MASIVA — al final para evitar picos de RAM ──────────────────────
    ("maeGC_CfListaPrecioDet",       "Detalle listas de precios (tabla más grande)"),
]

# ─────────────────────────────────────────────────────────────────────────────
# TIERS DE VOLUMEN
# ─────────────────────────────────────────────────────────────────────────────
# Cada tier define parámetros de descarga seguros para evitar OOM y timeouts.
#
# CATALOGO : < 10 000 filas  — tablas pequeñas, carga total en un chunk
# MEDIA    : 10 000 – 200 000 — filas medianas, streaming 2 chunks aprox.
# GRANDE   : 200 000 – 1 000 000 — histórico grande, chunk conservador
# MASIVA   : > 1 000 000         — tabla crítica, chunk pequeño + pausa entre chunks
#
# chunk_size  : filas por fetch (fetchmany). Balancear RAM vs. RTT.
# chunk_pause : segundos de pausa luego de cada chunk (reduce presión I/O)
# timeout     : timeout de query en segundos (para el cursor SQL Server)
# max_retries : reintentos ante error transitorio de red/VPN
# order_priority : 1 (primero) → 4 (último)
# ─────────────────────────────────────────────────────────────────────────────

TIER_CONFIG: Dict[str, Dict[str, Any]] = {
    "CATALOGO": {
        "label": "Catálogo",
        "filas_min": 0,
        "filas_max": 9_999,
        "chunk_size": 5_000,
        "chunk_pause": 0.0,
        "timeout": 120,
        "max_retries": 2,
        "order_priority": 1,
        "color_css": "var(--green)",
        "badge_css": "tier-cat",
        "descripcion": "Tablas pequeñas (< 10 K filas). Sin pausa entre chunks. "
                       "Descarga completa en 1-2 chunks.",
    },
    "MEDIA": {
        "label": "Media",
        "filas_min": 10_000,
        "filas_max": 199_999,
        "chunk_size": 10_000,
        "chunk_pause": 0.0,
        "timeout": 300,
        "max_retries": 2,
        "order_priority": 2,
        "color_css": "var(--cyan2)",
        "badge_css": "tier-med",
        "descripcion": "Tablas medianas (10 K – 200 K). Streaming estándar.",
    },
    "GRANDE": {
        "label": "Grande",
        "filas_min": 200_000,
        "filas_max": 999_999,
        "chunk_size": 20_000,
        "chunk_pause": 0.1,
        "timeout": 600,
        "max_retries": 3,
        "order_priority": 3,
        "color_css": "var(--yellow)",
        "badge_css": "tier-grd",
        "descripcion": "Histórico grande (200 K – 1 M). Pausa 0.1 s entre chunks "
                       "para reducir presión en SQL Server.",
    },
    "MASIVA": {
        "label": "Masiva",
        "filas_min": 1_000_000,
        "filas_max": 10**12,
        "chunk_size": 50_000,
        "chunk_pause": 0.5,
        "timeout": 1800,
        "max_retries": 3,
        "order_priority": 4,
        "color_css": "var(--red)",
        "badge_css": "tier-mas",
        "descripcion": "Tabla masiva (> 1 M). Chunk grande + pausa 0.5 s. "
                       "Ejecutar en horario de baja carga. "
                       "Monitorear RAM durante la descarga.",
    },
}


def clasificar_tier(filas: Optional[int]) -> str:
    """
    ============================================================================
    Función         : clasificar_tier
    Descripción     : Clasifica una tabla en CATALOGO/MEDIA/GRANDE/MASIVA
                      según su conteo de filas. Usa comparaciones enteras puras
                      para evitar error de punto flotante.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : TIER_CONFIG (dict local)
    Ingesta         : filas (int | None) — None si la tabla no existe en el país
    Devolución      : str — clave del tier ('CATALOGO','MEDIA','GRANDE','MASIVA')
    Uso             : tier = clasificar_tier(50_494_621)  # → 'MASIVA'
    ============================================================================
    """
    if filas is None:
        return "CATALOGO"  # tabla ausente → peso mínimo
    for nombre_tier, cfg in TIER_CONFIG.items():
        if cfg["filas_min"] <= filas <= cfg["filas_max"]:
            return nombre_tier
    return "MASIVA"


# ─────────────────────────────────────────────────────────────────────────────
# CONEXIÓN (mismo patrón que investiga.py / ajuste/helpers.py)
# ─────────────────────────────────────────────────────────────────────────────

def _get_credentials(pais: str) -> Tuple[str, str, str, str]:
    """
    ============================================================================
    Función         : _get_credentials
    Descripción     : Resuelve credenciales SQL Server desde paises_config.json + .env.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : paises_config.json, .env
    Ingesta         : pais (str)
    Devolución      : Tuple[server, database, user, password]
    Uso             : s, d, u, p = _get_credentials("CHILE")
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
    Descripción     : Conecta via pymssql (primario) o pyodbc (fallback).
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : SQL Server via VPN
    Ingesta         : pais (str)
    Devolución      : Tuple[conn | None, driver_str, error_str | None]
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
    return None, "", "Sin drivers (pymssql / pyodbc)"


# ─────────────────────────────────────────────────────────────────────────────
# QUERY: conteo real de filas por tabla (usa partition_stats — ultra rápido,
# no hace full scan, solo lee metadata de páginas de SQL Server)
# ─────────────────────────────────────────────────────────────────────────────

_Q_ROW_COUNTS = """
SELECT
    o.name                              AS tabla,
    SUM(p.row_count)                    AS filas_reales,
    SUM(a.total_pages) * 8 / 1024.0    AS mb_total,
    o.create_date,
    o.modify_date
FROM   sys.objects o
JOIN   sys.indexes i
       ON  i.object_id = o.object_id
       AND i.type      IN (0, 1)           -- heap o clustered
LEFT JOIN sys.dm_db_partition_stats p
       ON  p.object_id = i.object_id
       AND p.index_id  = i.index_id
LEFT JOIN sys.allocation_units a
       ON  a.container_id = p.partition_id
WHERE  o.type = 'U'
  AND  UPPER(o.name) IN ({placeholders})
GROUP BY o.name, o.create_date, o.modify_date
"""

# Estimación tiempo de descarga (segundos por millón de filas)
# Basado en throughput típico pyodbc/pymssql sobre VPN empresarial
_SEG_POR_MILLON = Decimal("45")   # cifra conservadora (ajustar según mediciones reales)


def _estimar_tiempo(filas: Optional[int], chunk_size: int) -> str:
    """
    ============================================================================
    Función         : _estimar_tiempo
    Descripción     : Estima tiempo de descarga usando Decimal para evitar
                      acumulación de error de punto flotante (AGENTS.MD §5).
                      Retorna string legible (ej. '2 min 30 s').
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : None
    Ingesta         : filas (int | None), chunk_size (int)
    Devolución      : str — tiempo estimado formateado
    Uso             : t = _estimar_tiempo(1_862_406, 20_000)
    ============================================================================
    """
    if not filas:
        return "< 5 s"
    filas_d     = Decimal(filas)
    millon      = Decimal("1_000_000")
    seg_total   = (filas_d / millon * _SEG_POR_MILLON).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    )
    seg_int = int(seg_total)
    if seg_int < 60:
        return f"~{seg_int} s"
    minutos = seg_int // 60
    segs    = seg_int % 60
    if minutos < 60:
        return f"~{minutos} min {segs:02d} s"
    horas = minutos // 60
    mins  = minutos % 60
    return f"~{horas} h {mins:02d} min"


# ─────────────────────────────────────────────────────────────────────────────
# CLASES DE RESULTADOS
# ─────────────────────────────────────────────────────────────────────────────

class TablaInfo:
    """Información de una tabla para un país específico."""
    __slots__ = ("tabla", "descripcion", "pais", "existe", "filas",
                 "mb_total", "create_date", "modify_date",
                 "tier", "chunk_size", "chunk_pause",
                 "timeout", "max_retries", "orden",
                 "tiempo_estimado", "error")

    def __init__(self, tabla: str, descripcion: str, pais: str):
        self.tabla:          str           = tabla
        self.descripcion:    str           = descripcion
        self.pais:           str           = pais
        self.existe:         bool          = False
        self.filas:          Optional[int] = None
        self.mb_total:       Decimal       = Decimal("0")
        self.create_date:    str           = ""
        self.modify_date:    str           = ""
        self.tier:           str           = "CATALOGO"
        self.chunk_size:     int           = 5_000
        self.chunk_pause:    float         = 0.0
        self.timeout:        int           = 120
        self.max_retries:    int           = 2
        self.orden:          int           = 0
        self.tiempo_estimado: str          = "—"
        self.error:          str           = ""

    def aplicar_tier(self) -> None:
        """Asigna parámetros de descarga según el tier clasificado."""
        self.tier = clasificar_tier(self.filas)
        cfg = TIER_CONFIG[self.tier]
        self.chunk_size   = cfg["chunk_size"]
        self.chunk_pause  = cfg["chunk_pause"]
        self.timeout      = cfg["timeout"]
        self.max_retries  = cfg["max_retries"]
        self.tiempo_estimado = _estimar_tiempo(self.filas, self.chunk_size)


class PlanPais:
    """Plan completo de descarga para un país."""
    def __init__(self, pais: str):
        self.pais:      str            = pais
        self.server:    str            = ""
        self.database:  str            = ""
        self.driver:    str            = ""
        self.ok:        bool           = False
        self.error:     Optional[str]  = None
        self.elapsed_s: float          = 0.0
        self.tablas:    List[TablaInfo] = []

    @property
    def total_filas(self) -> int:
        return sum(t.filas or 0 for t in self.tablas)

    @property
    def total_mb(self) -> Decimal:
        return sum((t.mb_total for t in self.tablas), Decimal("0")).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )

    @property
    def tiempo_total_estimado(self) -> str:
        return _estimar_tiempo(self.total_filas, 10_000)

    @property
    def tablas_por_orden(self) -> List[TablaInfo]:
        return sorted(self.tablas, key=lambda t: (TIER_CONFIG[t.tier]["order_priority"],
                                                   TABLAS_INVENTARIO.index((t.tabla, t.descripcion))
                                                   if (t.tabla, t.descripcion) in TABLAS_INVENTARIO else 99))

    def conteo_por_tier(self) -> Dict[str, int]:
        conteo = {k: 0 for k in TIER_CONFIG}
        for t in self.tablas:
            if t.existe:
                conteo[t.tier] = conteo.get(t.tier, 0) + 1
        return conteo


# ─────────────────────────────────────────────────────────────────────────────
# AUDITORÍA DE CONTEOS
# ─────────────────────────────────────────────────────────────────────────────

def planificar_pais(pais: str) -> PlanPais:
    """
    ============================================================================
    Función         : planificar_pais
    Descripción     : Conecta al SQL Server del país, obtiene conteos reales
                      de filas para las 25 tablas vía sys.dm_db_partition_stats
                      (sin full scan), clasifica en tiers y asigna parámetros
                      óptimos de descarga. Sin conteo falso de punto flotante:
                      todas las proporciones usan Decimal.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : SQL Server via VPN (pymssql / pyodbc)
    Ingesta         : pais (str)
    Devolución      : PlanPais con tablas clasificadas y parametrizadas
    Uso             : plan = planificar_pais("CHILE")
    ============================================================================
    """
    t0 = time.perf_counter()
    plan = PlanPais(pais)
    server, database, _, _ = _get_credentials(pais)
    plan.server   = server
    plan.database = database

    log.info(f"  ┌── {pais}: obteniendo conteos en {server}/{database} …")

    conn, driver, err = _connect(pais)
    plan.elapsed_s = time.perf_counter() - t0

    nombres_tablas = [t[0] for t in TABLAS_INVENTARIO]

    if err or conn is None:
        plan.error  = err or "Conexión fallida"
        plan.ok     = False
        log.error(f"  └── {pais}: {plan.error}")
        # Crear TablaInfo vacía para cada tabla (sin datos de fila)
        for nombre, desc in TABLAS_INVENTARIO:
            ti       = TablaInfo(nombre, desc, pais)
            ti.error = plan.error
            ti.aplicar_tier()
            plan.tablas.append(ti)
        return plan

    plan.ok     = True
    plan.driver = driver

    try:
        cur = conn.cursor()

        # ── Query con placeholders según driver ───────────────────────────────
        placeholders = ", ".join(
            ["?" if driver == "pyodbc" else "%s"] * len(nombres_tablas)
        )
        nombres_upper = [n.upper() for n in nombres_tablas]
        query = _Q_ROW_COUNTS.format(placeholders=placeholders)

        cur.execute(query, nombres_upper)
        cols         = [d[0] for d in cur.description]
        rows_db      = [dict(zip(cols, row)) for row in cur.fetchall()]
        cur.close()
        conn.close()

        # Indexar por nombre (upper)
        db_index = {str(r["tabla"]).upper(): r for r in rows_db}

        # Construir TablaInfo para cada tabla del inventario
        for orden_idx, (nombre, desc) in enumerate(TABLAS_INVENTARIO, start=1):
            ti        = TablaInfo(nombre, desc, pais)
            ti.orden  = orden_idx

            dato = db_index.get(nombre.upper())
            if dato:
                ti.existe = True
                raw_filas = dato.get("filas_reales")
                ti.filas  = int(raw_filas) if raw_filas is not None else 0

                # mb_total con Decimal para evitar pérdida de precisión
                raw_mb   = dato.get("mb_total") or 0
                ti.mb_total = Decimal(str(raw_mb)).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                cd = dato.get("create_date")
                md = dato.get("modify_date")
                ti.create_date = str(cd)[:10] if cd else ""
                ti.modify_date = str(md)[:10] if md else ""
            else:
                ti.existe = False

            ti.aplicar_tier()
            plan.tablas.append(ti)

    except Exception as exc:
        plan.error = str(exc)
        log.error(f"  │   {pais}: {plan.error}")
        try:
            conn.close()
        except Exception:
            pass
        # Marcar todas como error
        for nombre, desc in TABLAS_INVENTARIO:
            ti       = TablaInfo(nombre, desc, pais)
            ti.error = plan.error
            ti.aplicar_tier()
            plan.tablas.append(ti)

    plan.elapsed_s = time.perf_counter() - t0
    tier_c = plan.conteo_por_tier()
    log.info(
        f"  └── {pais}: {plan.total_filas:,} filas totales | "
        f"{plan.total_mb} MB | "
        f"CAT:{tier_c.get('CATALOGO',0)} MED:{tier_c.get('MEDIA',0)} "
        f"GRD:{tier_c.get('GRANDE',0)} MAS:{tier_c.get('MASIVA',0)} | "
        f"[{plan.elapsed_s:.1f}s]"
    )
    return plan


# ─────────────────────────────────────────────────────────────────────────────
# GENERADORES DE SALIDA
# ─────────────────────────────────────────────────────────────────────────────

_CSS = """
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
    --purple: #a371f7;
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
    background: var(--bg0); color: var(--text0);
    font-family: var(--font); font-size: 14px;
    line-height: 1.6; padding: 32px 24px;
}
.hdr { border-left: 4px solid var(--cyan); padding: 0 0 0 20px; margin-bottom: 36px; }
.hdr h1 {
    font-size: 2rem; font-weight: 700;
    background: linear-gradient(90deg, var(--cyan) 0%, var(--cyan3) 100%);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    letter-spacing: -.02em;
}
.hdr .sub { color: var(--text1); font-size: .85rem; margin-top: 4px; }
.hdr .ts  { font-family: var(--mono); font-size: .72rem; color: var(--cyan2); margin-top: 2px; }

/* Cards */
.cards { display: flex; gap: 16px; flex-wrap: wrap; margin-bottom: 32px; }
.card {
    background: var(--bg1); border: 1px solid var(--border);
    border-radius: var(--radius); padding: 18px 22px;
    min-width: 140px; flex: 1; box-shadow: var(--shadow);
    transition: border-color .2s;
}
.card:hover { border-color: var(--cyan2); }
.card .val {
    font-size: 2.2rem; font-weight: 700; line-height: 1;
    background: linear-gradient(135deg, var(--cyan) 0%, var(--cyan3) 100%);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.card .lbl { color: var(--text1); font-size: .76rem;
             text-transform: uppercase; letter-spacing: .06em; margin-top: 6px; }
.card.green .val { -webkit-text-fill-color: var(--green); }
.card.red   .val { -webkit-text-fill-color: var(--red);   }
.card.yellow.val { -webkit-text-fill-color: var(--yellow); }

/* Section */
h2 {
    font-size: 1.05rem; font-weight: 600;
    border-bottom: 1px solid var(--border);
    padding-bottom: 8px; margin: 32px 0 16px;
    display: flex; align-items: center; gap: 8px;
}
h3 { font-size: .92rem; font-weight: 600; color: var(--cyan2); margin-bottom: 10px; }

/* Badges */
.badge {
    display: inline-block; padding: 2px 9px;
    border-radius: 20px; font-size: .72rem; font-weight: 600;
    font-family: var(--mono); white-space: nowrap;
}
.badge.ok   { background: rgba(63,185,80,.15); color: var(--green); border: 1px solid rgba(63,185,80,.3); }
.badge.err  { background: rgba(248,81,73,.15);  color: var(--red);  border: 1px solid rgba(248,81,73,.3); }
.badge.info { background: rgba(88,215,247,.12); color: var(--cyan2); border: 1px solid rgba(88,215,247,.25); }

/* Tier badges */
.tier-cat { background: rgba(63,185,80,.15);  color: var(--green);  border: 1px solid rgba(63,185,80,.3);  font-family: var(--mono); font-size: .7rem; padding: 2px 8px; border-radius: 20px; display: inline-block; }
.tier-med { background: rgba(88,215,247,.12); color: var(--cyan2);  border: 1px solid rgba(88,215,247,.25); font-family: var(--mono); font-size: .7rem; padding: 2px 8px; border-radius: 20px; display: inline-block; }
.tier-grd { background: rgba(210,153,34,.15); color: var(--yellow); border: 1px solid rgba(210,153,34,.3); font-family: var(--mono); font-size: .7rem; padding: 2px 8px; border-radius: 20px; display: inline-block; }
.tier-mas { background: rgba(248,81,73,.15);  color: var(--red);    border: 1px solid rgba(248,81,73,.3);  font-family: var(--mono); font-size: .7rem; padding: 2px 8px; border-radius: 20px; display: inline-block; }
.badge-noex { background: rgba(110,118,129,.15); color: var(--text2); border: 1px solid rgba(110,118,129,.25); font-family: var(--mono); font-size: .7rem; padding: 2px 8px; border-radius: 20px; display: inline-block; }

/* Tabla */
.tbl-wrap { overflow-x: auto; border-radius: var(--radius); border: 1px solid var(--border); box-shadow: var(--shadow); margin-bottom: 24px; }
table { width: 100%; border-collapse: collapse; }
thead tr { background: var(--bg3); }
thead th { padding: 10px 14px; text-align: left; font-size: .7rem; font-weight: 600; text-transform: uppercase; letter-spacing: .07em; color: var(--cyan2); border-bottom: 1px solid var(--border); white-space: nowrap; }
tbody tr { border-bottom: 1px solid var(--border); transition: background .15s; }
tbody tr:last-child { border-bottom: none; }
tbody tr:hover { background: var(--bg2); }
tbody td { padding: 7px 14px; font-size: .82rem; vertical-align: middle; }
td.mono { font-family: var(--mono); font-size: .76rem; color: var(--cyan2); }
td.dim  { color: var(--text1); font-size: .76rem; }
td.num  { text-align: right; font-family: var(--mono); font-size: .76rem; }
tr.tier-mas-row { border-left: 3px solid var(--red); }
tr.tier-grd-row { border-left: 3px solid var(--yellow); }

/* País section */
.pais-section { background: var(--bg1); border: 1px solid var(--border); border-radius: var(--radius); padding: 24px; margin-bottom: 24px; box-shadow: var(--shadow); }
.pais-hdr { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 16px; }
.pais-title { font-size: 1rem; font-weight: 700; }
.pais-meta  { font-family: var(--mono); font-size: .72rem; color: var(--text1); }

/* Tiers summary */
.tier-summary { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 16px; }
.tier-pill { background: var(--bg3); border: 1px solid var(--border); border-radius: 6px; padding: 8px 14px; text-align: center; }
.tier-pill .tp-val { font-size: 1.4rem; font-weight: 700; }
.tier-pill .tp-lbl { font-size: .68rem; color: var(--text1); text-transform: uppercase; }

/* Leyenda */
.leyenda { display: flex; gap: 16px; flex-wrap: wrap; margin-bottom: 20px; font-size: .78rem; }
.ley-item { display: flex; align-items: center; gap: 6px; }

/* Alerta */
.alert { background: rgba(210,153,34,.10); border: 1px solid rgba(210,153,34,.3); border-radius: var(--radius); padding: 12px 16px; margin-bottom: 20px; font-size: .82rem; color: var(--yellow); }
.alert-red { background: rgba(248,81,73,.10); border: 1px solid rgba(248,81,73,.3); border-radius: var(--radius); padding: 12px 16px; margin-bottom: 20px; font-size: .82rem; color: var(--red); }

/* Instrucciones */
.instrucciones { background: var(--bg2); border: 1px solid var(--border); border-radius: var(--radius); padding: 20px 24px; margin-bottom: 24px; }
.instrucciones pre { font-family: var(--mono); font-size: .76rem; color: var(--cyan2); white-space: pre-wrap; line-height: 1.8; }
.instrucciones .comment { color: var(--text1); }

footer { margin-top: 40px; padding-top: 16px; border-top: 1px solid var(--border); color: var(--text2); font-size: .72rem; font-family: var(--mono); text-align: center; }
"""


def generar_html_plan(planes: List[PlanPais], ts: str) -> str:
    """
    ============================================================================
    Función         : generar_html_plan
    Descripción     : Genera dashboard HTML del plan de descarga masiva.
                      Incluye: resumen global, leyenda de tiers, plan por país
                      con tabla de ejecución ordenada por tier/prioridad,
                      e instrucciones de uso de download_and_load_table().
                      Diseño SKILL.MD: bg oscuro, acentos celeste, Space Grotesk.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : None
    Ingesta         : planes (List[PlanPais]), ts (str timestamp)
    Devolución      : str HTML completo (UTF-8)
    Uso             : html = generar_html_plan(planes, "2026-02-25_15-00-00")
    ============================================================================
    """
    total_filas_global = sum(p.total_filas for p in planes)
    total_mb_global    = sum((p.total_mb for p in planes), Decimal("0")).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )
    total_tablas     = len(TABLAS_INVENTARIO)
    paises_conectados = sum(1 for p in planes if p.ok)
    tiempo_total     = _estimar_tiempo(total_filas_global, 10_000)

    parts: List[str] = [f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Plan Descarga Masiva — GENOMMA LAB {ts}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="hdr">
  <h1>⬇ Plan de Descarga Masiva SQL Server → Snowflake</h1>
  <p class="sub">GENOMMA LAB LATAM · 4 Países · {total_tablas} Tablas por País · Clasificación por Tiers de Volumen</p>
  <p class="ts">Generado: {ts.replace('_',' ')} &nbsp;|&nbsp;
     Total filas (todos los países): {total_filas_global:,} &nbsp;|&nbsp;
     Volumen estimado: {total_mb_global} MB &nbsp;|&nbsp;
     Tiempo total estimado: {tiempo_total}</p>
</div>

<!-- Métricas globales -->
<div class="cards">
  <div class="card">
    <div class="val">{paises_conectados}/{len(planes)}</div>
    <div class="lbl">Países con conexión</div>
  </div>
  <div class="card">
    <div class="val">{total_tablas}</div>
    <div class="lbl">Tablas por país</div>
  </div>
  <div class="card">
    <div class="val">{total_filas_global:,}</div>
    <div class="lbl">Filas totales (suma 4 países)</div>
  </div>
  <div class="card">
    <div class="val">{total_mb_global} MB</div>
    <div class="lbl">Volumen total estimado</div>
  </div>
  <div class="card">
    <div class="val">{tiempo_total}</div>
    <div class="lbl">Tiempo total estimado</div>
  </div>
</div>

<!-- Leyenda de tiers -->
<h2>📊 Clasificación de Tiers de Volumen</h2>
<div class="tbl-wrap">
<table>
  <thead><tr>
    <th>Tier</th><th>Rango de filas</th>
    <th>chunk_size</th><th>chunk_pause</th>
    <th>timeout (s)</th><th>max_retries</th><th>Estrategia</th>
  </tr></thead>
  <tbody>
"""]

    for tier_key, tc in TIER_CONFIG.items():
        rango = f"{tc['filas_min']:,} – {tc['filas_max']:,}" if tc["filas_max"] < 10**12 else f"> {tc['filas_min']:,}"
        parts.append(f"""
    <tr>
      <td><span class="{tc['badge_css']}">{tc['label'].upper()}</span></td>
      <td class="num">{rango}</td>
      <td class="num" style="color:var(--cyan2)">{tc['chunk_size']:,}</td>
      <td class="num">{tc['chunk_pause']} s</td>
      <td class="num">{tc['timeout']}</td>
      <td class="num">{tc['max_retries']}</td>
      <td class="dim">{tc['descripcion']}</td>
    </tr>
""")

    parts.append("  </tbody></table></div>")

    # ── Plan por país ──────────────────────────────────────────────────────
    parts.append('<h2>🌎 Plan de Descarga por País</h2>')

    for plan in planes:
        tier_c = plan.conteo_por_tier()
        conn_badge = f"<span class='badge ok'>{plan.driver}</span>" if plan.ok else "<span class='badge err'>SIN CONEXIÓN</span>"

        parts.append(f"""
<div class="pais-section">
  <div class="pais-hdr">
    <span class="pais-title">🏳 {plan.pais}</span>
    <span class="pais-meta">
      {conn_badge} &nbsp; {plan.server} → <b>{plan.database}</b>
      &nbsp; | {plan.total_filas:,} filas &nbsp;|&nbsp; {plan.total_mb} MB
      &nbsp;|&nbsp; ⏱ consulta: {plan.elapsed_s:.1f}s
      &nbsp;|&nbsp; Descarga est.: <b>{plan.tiempo_total_estimado}</b>
    </span>
  </div>
""")

        if plan.error and not plan.ok:
            parts.append(f"<p class='alert-red'>⛔ {plan.error}</p>")

        # Pills de tiers
        parts.append('<div class="tier-summary">')
        for tier_key, tc in TIER_CONFIG.items():
            cnt = tier_c.get(tier_key, 0)
            parts.append(f"""
  <div class="tier-pill">
    <div class="tp-val" style="color:{tc['color_css']}">{cnt}</div>
    <div class="tp-lbl">{tc['label']}</div>
  </div>
""")
        parts.append('</div>')  # tier-summary

        # Tabla de ejecución en orden
        parts.append("""
  <div class="tbl-wrap">
  <table>
    <thead><tr>
      <th>Orden</th><th>Tabla SQL</th><th>Descripción</th>
      <th>Tier</th><th>Filas reales</th><th>MB</th>
      <th>chunk_size</th><th>pause</th><th>timeout</th>
      <th>Tiempo est.</th><th>Creado</th><th>Modificado</th>
    </tr></thead>
    <tbody>
""")
        for orden_exec, ti in enumerate(plan.tablas_por_orden, 1):
            tier_css = TIER_CONFIG[ti.tier]["badge_css"]
            row_cls  = "tier-mas-row" if ti.tier == "MASIVA" else (
                       "tier-grd-row" if ti.tier == "GRANDE" else "")
            filas_str = f"{ti.filas:,}" if ti.filas is not None else "—"
            if not ti.existe:
                badge_estado = "<span class='badge-noex'>NO EXISTE</span>"
                filas_str    = "—"
            else:
                badge_estado = f"<span class='{tier_cls}'></span>" if False else ""

            parts.append(f"""
      <tr class="{row_cls}">
        <td class="num">{orden_exec}</td>
        <td class="mono">{ti.tabla}</td>
        <td class="dim">{ti.descripcion}</td>
        <td>
          {f"<span class='{tier_css}'>{TIER_CONFIG[ti.tier]['label'].upper()}</span>" if ti.existe else "<span class='badge-noex'>NO EXISTE</span>"}
        </td>
        <td class="num">{filas_str}</td>
        <td class="num">{str(ti.mb_total) if ti.existe else '—'}</td>
        <td class="num">{ti.chunk_size:,}</td>
        <td class="num">{ti.chunk_pause}</td>
        <td class="num">{ti.timeout}</td>
        <td class="dim">{ti.tiempo_estimado}</td>
        <td class="dim">{ti.create_date or '—'}</td>
        <td class="dim">{ti.modify_date or '—'}</td>
      </tr>
""")
        parts.append("    </tbody></table></div>")

        # Instrucciones de código para este país
        lineas_codigo = []
        for ti in plan.tablas_por_orden:
            if not ti.existe:
                lineas_codigo.append(
                    f'<span class="comment"># SKIP: {ti.tabla} — no existe en {plan.pais}</span>'
                )
                continue
            lineas_codigo.append(
                f'agent.download_and_load_table("{plan.pais}", "dbo.{ti.tabla}", '
                f'chunk_size={ti.chunk_size}, sample_rows=10_000)'
                + (f'  <span class="comment"># MASIVA — monitorear RAM</span>' if ti.tier == "MASIVA" else
                   f'  <span class="comment"># {TIER_CONFIG[ti.tier]["label"]} | ~{ti.filas:,} filas</span>' if ti.filas else "")
            )

        code_html = "\n".join(lineas_codigo)
        parts.append(f"""
  <h3>🐍 Llamadas sugeridas — <code>download_and_load_table()</code></h3>
  <div class="instrucciones">
    <pre><span class="comment"># {plan.pais} — orden de ejecución recomendado (catálogos → masivos)</span>
{code_html}
</pre>
  </div>
</div>
""")

    # ── Alerta tablas masivas ────────────────────────────────────────────────
    masivas_globales: List[Tuple[str, str, int]] = []
    for plan in planes:
        for ti in plan.tablas:
            if ti.tier == "MASIVA" and ti.filas:
                masivas_globales.append((plan.pais, ti.tabla, ti.filas))

    if masivas_globales:
        items_html = " ".join(
            f"<b>{p}</b>/{t} ({f:,} filas)" for p, t, f in masivas_globales
        )
        parts.append(f"""
<div class="alert">
  <strong>⚠ Tablas MASIVAS detectadas ({len(masivas_globales)}):</strong> {items_html}<br>
  Recomendación: ejecutar durante ventana de baja carga (21:00–06:00 UTC-5).
  Monitorear RAM del proceso Python (objetivo: &lt; 2 GB pico).
  El método <code>download_and_load_table()</code> usa streaming chunk-by-chunk
  por lo que <b>no materializa el DataFrame completo</b> en memoria.
</div>
""")

    # ── Footer ─────────────────────────────────────────────────────────────
    parts.append(f"""
<footer>
  GENOMMA LAB LATAM Data Platform &nbsp;·&nbsp;
  plan_descarga_masiva.py v1.0.0 &nbsp;·&nbsp;
  Generado: {ts.replace('_', ' ')} &nbsp;·&nbsp;
  Python {sys.version.split()[0]}
</footer>
</body>
</html>
""")
    return "\n".join(parts)


def generar_csv_plan(planes: List[PlanPais]) -> str:
    """
    ============================================================================
    Función         : generar_csv_plan
    Descripción     : Genera CSV con parámetros técnicos detallados por tabla/país.
                      UTF-8 con BOM para compatibilidad con Excel.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : None
    Ingesta         : planes (List[PlanPais])
    Devolución      : str CSV (utf-8-sig)
    Uso             : csv_str = generar_csv_plan(planes)
    ============================================================================
    """
    import io
    buf = io.StringIO()
    w   = csv.writer(buf)

    w.writerow([
        "PAIS", "SERVIDOR", "BASE_DATOS",
        "ORDEN_EJECUCION", "TABLA", "DESCRIPCION",
        "TIER", "EXISTE",
        "FILAS_REALES", "MB_TOTAL",
        "CHUNK_SIZE", "CHUNK_PAUSE_S", "TIMEOUT_S", "MAX_RETRIES",
        "TIEMPO_ESTIMADO",
        "CREATE_DATE", "MODIFY_DATE",
        "LLAMADA_PYTHON",
    ])

    for plan in planes:
        for orden_exec, ti in enumerate(plan.tablas_por_orden, 1):
            # Decimal → str para evitar notación científica en el CSV
            mb_str = str(ti.mb_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
            llamada = (
                f'agent.download_and_load_table("{plan.pais}", "dbo.{ti.tabla}", '
                f'chunk_size={ti.chunk_size}, sample_rows=10_000)'
                if ti.existe else "# NO EXISTE"
            )
            w.writerow([
                plan.pais, plan.server, plan.database,
                orden_exec, ti.tabla, ti.descripcion,
                ti.tier, "SI" if ti.existe else "NO",
                ti.filas if ti.filas is not None else "",
                mb_str if ti.existe else "",
                ti.chunk_size, ti.chunk_pause, ti.timeout, ti.max_retries,
                ti.tiempo_estimado,
                ti.create_date, ti.modify_date,
                llamada,
            ])

    return buf.getvalue()


def generar_txt_plan(plan: PlanPais, ts: str) -> str:
    """
    ============================================================================
    Función         : generar_txt_plan
    Descripción     : Genera plan de ejecución TXT para un país.
                      Incluye la lista ordenada de llamadas Python listas
                      para copiar/pegar, con parámetros técnicos.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : None
    Ingesta         : plan (PlanPais), ts (str timestamp)
    Devolución      : str texto plano UTF-8
    Uso             : txt = generar_txt_plan(plan, "2026-02-25_15-00-00")
    ============================================================================
    """
    SEP = "=" * 80
    sep = "-" * 80
    lines = [
        SEP,
        f"  PLAN DE DESCARGA MASIVA — {plan.pais}",
        f"  GENOMMA LAB LATAM Data Platform",
        f"  Generado: {ts.replace('_', ' ')}",
        SEP,
        f"  Servidor   : {plan.server}",
        f"  Base datos : {plan.database}",
        f"  Driver     : {plan.driver or 'N/A'}",
        f"  Filas total: {plan.total_filas:,}",
        f"  MB total   : {plan.total_mb}",
        f"  Tiempo est.: {plan.tiempo_total_estimado}",
        f"  Tiempo conn: {plan.elapsed_s:.1f} s",
        sep,
    ]

    if not plan.ok:
        lines += [f"  ⛔ SIN CONEXIÓN: {plan.error}", SEP, ""]
        return "\n".join(lines)

    tier_c = plan.conteo_por_tier()
    lines += [
        f"  Tiers: CATALOGO={tier_c.get('CATALOGO',0)}  "
        f"MEDIA={tier_c.get('MEDIA',0)}  "
        f"GRANDE={tier_c.get('GRANDE',0)}  "
        f"MASIVA={tier_c.get('MASIVA',0)}",
        sep, "",
        "  ORDEN DE EJECUCIÓN",
        sep,
        f"  {'#':<4} {'TABLA':<40} {'TIER':<10} {'FILAS':>14}  "
        f"{'chunk':>8}  {'pause':>6}  {'timeout':>8}  {'EST.':>12}",
        sep,
    ]

    for orden_exec, ti in enumerate(plan.tablas_por_orden, 1):
        filas_str  = f"{ti.filas:>14,}" if ti.filas is not None else "             —"
        tier_label = TIER_CONFIG[ti.tier]["label"].upper()
        existe_mark = "" if ti.existe else " [NO EXISTE]"
        lines.append(
            f"  {orden_exec:<4} {ti.tabla:<40} "
            f"{tier_label + existe_mark:<10} "
            f"{filas_str}  "
            f"{ti.chunk_size:>8,}  "
            f"{ti.chunk_pause:>6.1f}  "
            f"{ti.timeout:>8}  "
            f"{ti.tiempo_estimado:>12}"
        )

    lines += [
        "", sep,
        "  LLAMADAS PYTHON — LISTAS PARA COPIAR/PEGAR",
        sep,
        f"  # Pegar dentro del loop de download_and_load_table() para {plan.pais}",
        "",
    ]
    for ti in plan.tablas_por_orden:
        if not ti.existe:
            lines.append(f"  # SKIP: dbo.{ti.tabla} — no existe en {plan.pais}")
            continue
        tier_label = TIER_CONFIG[ti.tier]["label"].upper()
        nota = ""
        if ti.tier == "MASIVA":
            nota = "  # ⚠ MASIVA — monitorear RAM / ejecutar en horario bajo"
        lines.append(
            f"  agent.download_and_load_table("
            f'"{plan.pais}", "dbo.{ti.tabla}", '
            f"chunk_size={ti.chunk_size}, sample_rows=10_000){nota}"
        )

    lines += ["", SEP, "  FIN DEL PLAN", SEP]
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main() -> int:
    """
    ============================================================================
    Función         : main
    Descripción     : Orquesta el plan completo:
                      1. Conecta a los 4 países vía VPN
                      2. Obtiene conteos REALES via sys.dm_db_partition_stats
                      3. Clasifica tablas en tiers CATALOGO/MEDIA/GRANDE/MASIVA
                      4. Genera HTML plan + CSV parámetros + TXT por país
                      5. Imprime resumen a consola con el orden de ejecución
                         y llamadas Python listas para pegar.
    Fecha           : 2026-02-25
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : SQL Server via VPN (4 países LATAM)
    Ingesta         : None
    Devolución      : int — código de salida (0=OK, 1=errores)
    Uso             : python investigacion/plan_descarga_masiva.py
    ============================================================================
    """
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    print()
    print("=" * 70)
    print(" ⬇  PLAN DE DESCARGA MASIVA — GENOMMA LAB LATAM")
    print(f"    {ts.replace('_', ' ')}")
    print("=" * 70)
    print(f"  Tablas inventario : {len(TABLAS_INVENTARIO)}")
    print(f"  Países            : {', '.join(PAISES)}")
    print(f"  Drivers           : pymssql={'✅' if PYMSSQL_OK else '❌'}  "
          f"pyodbc={'✅' if PYODBC_OK else '❌'}")
    print()

    # ── Planificar todos los países ───────────────────────────────────────
    planes: List[PlanPais] = []
    for pais in PAISES:
        log.info(f"Planificando {pais} …")
        plan = planificar_pais(pais)
        planes.append(plan)

    # ── Generar HTML ──────────────────────────────────────────────────────
    html_path    = INFO_DIR / f"plan_descarga_{ts}.html"
    latest_path  = INFO_DIR / "plan_descarga_LATEST.html"
    html_content = generar_html_plan(planes, ts)
    html_path.write_text(html_content, encoding="utf-8")
    latest_path.write_text(html_content, encoding="utf-8")

    # ── Generar CSV ───────────────────────────────────────────────────────
    csv_path = INFO_DIR / f"plan_descarga_{ts}.csv"
    csv_path.write_text(generar_csv_plan(planes), encoding="utf-8-sig")

    # ── Generar TXT por país ──────────────────────────────────────────────
    for plan in planes:
        txt_path = INFO_DIR / f"plan_{plan.pais}_{ts}.txt"
        txt_path.write_text(generar_txt_plan(plan, ts), encoding="utf-8")

    # ── Resumen consola ───────────────────────────────────────────────────
    print()
    print("=" * 70)
    print("  RESUMEN GLOBAL")
    print("=" * 70)
    print(f"  {'PAÍS':<12} {'CONN':<6} {'FILAS TOTAL':>16}  {'MB':>10}  "
          f"{'CAT':>4} {'MED':>4} {'GRD':>4} {'MAS':>4}  TIEMPO EST.")
    print("  " + "-" * 65)
    for plan in planes:
        conn = "✅" if plan.ok else "❌"
        tc   = plan.conteo_por_tier()
        print(
            f"  {plan.pais:<12} {conn:<6} {plan.total_filas:>16,}  "
            f"{str(plan.total_mb):>10}  "
            f"{tc.get('CATALOGO',0):>4} "
            f"{tc.get('MEDIA',0):>4} "
            f"{tc.get('GRANDE',0):>4} "
            f"{tc.get('MASIVA',0):>4}  "
            f"{plan.tiempo_total_estimado}"
        )

    total_f = sum(p.total_filas for p in planes)
    total_m = sum((p.total_mb for p in planes), Decimal("0")).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )
    print("  " + "-" * 65)
    print(f"  {'TOTAL':<12} {'':6} {total_f:>16,}  {str(total_m):>10}")
    print()
    print(f"  HTML  → {html_path.name}")
    print(f"  CSV   → {csv_path.name}")
    print(f"  TXTs  → plan_{{PAIS}}_{ts}.txt (1 por país)")
    print(f"  LIVE  → {latest_path.name}")
    print("=" * 70)
    print()

    errores = sum(1 for p in planes if not p.ok)
    return 0 if errores == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
