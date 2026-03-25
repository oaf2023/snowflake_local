# ============================================================================
# Archivo         : css_styles.py
# Descripción     : Sistema de diseño dark — celeste eléctrico / gris profundo
# Autor           : AI Agent / Oscar Fontana
# Fecha           : 2026-02-26
# Versión         : 9.0.1
# Lenguaje        : Python 3.10+
# Uso             : from ajuste.css_styles import PROFESSIONAL_CSS
# ============================================================================
"""Estilos CSS — dark theme neutro (sin azul/cyan)."""

PROFESSIONAL_CSS = """
<style>
/* ══════════════════════════════════════════════════════════════════
   FUENTES — Space Grotesk (UI) + JetBrains Mono (data)
   ══════════════════════════════════════════════════════════════════ */
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@300;400;500;600;700&family=JetBrains+Mono:wght@300;400;500;600&display=swap');

/* ══════════════════════════════════════════════════════════════════
   DESIGN TOKENS — Deep dark + electric cyan
   ══════════════════════════════════════════════════════════════════ */
:root {
    /* Acento (antes cyan) — neutro en grises */
    --cyan-100:      #F3F4F6;
    --cyan-200:      #E5E7EB;
    --cyan-300:      #D1D5DB;
    --cyan-400:      #9CA3AF;
    --cyan-500:      #6B7280;
    --cyan-600:      #4B5563;
    --cyan-700:      #374151;

    /* Fondos claros neutros */
    --bg-base:       #F6F7F9;   /* fondo de página */
    --bg-layer:      #FFFFFF;   /* cards / superficies */
    --bg-raised:     #F1F3F5;   /* inputs / hover */
    --bg-float:      #FFFFFF;   /* popovers */

    /* Bordes */
    --border-soft:   rgba(17, 24, 39, 0.08);
    --border-mid:    rgba(17, 24, 39, 0.16);
    --border-strong: rgba(17, 24, 39, 0.30);

    /* Texto */
    --text-hi:       #111827;   /* títulos / valores */
    --text-md:       #374151;   /* etiquetas */
    --text-lo:       #6B7280;   /* placeholders */

    /* Semánticos */
    --ok:            #3FB950;
    --ok-glow:       rgba(63,185,80,0.18);
    --warn:          #D29922;
    --warn-glow:     rgba(210,153,34,0.18);
    --err:           #F85149;
    --err-glow:      rgba(248,81,73,0.18);

    /* Tiers de descarga (sin azul) */
    --tier-cat:      var(--cyan-400);
    --tier-med:      var(--cyan-500);
    --tier-grd:      #FB923C;
    --tier-mas:      #F87171;

    /* Tipografía */
    --font:          'Space Grotesk', sans-serif;
    --font-mono:     'JetBrains Mono', monospace;

    /* Geometría */
    --radius:        14px;
    --radius-sm:     9px;
    --radius-xs:     5px;

    /* Sombras / glow (neutro) */
    --glow-sm:       0 0 12px rgba(255,255,255,0.08);
    --glow-md:       0 0 28px rgba(255,255,255,0.10);
    --glow-lg:       0 0 60px rgba(255,255,255,0.06);
    --shadow:        0 6px 24px rgba(17,24,39,0.08);
}

/* ══════════════════════════════════════════════════════════════════
   RESET / BASE
   ══════════════════════════════════════════════════════════════════ */
html, body, [class*="css"] {
    font-family: var(--font) !important;
    color: var(--text-hi);
}

/* Fondo de página con malla de gradiente */
.stApp {
    background: var(--bg-base) !important;
    min-height: 100vh;
}

/* ══════════════════════════════════════════════════════════════════
   HEADER PRINCIPAL
   ══════════════════════════════════════════════════════════════════ */
.sf-header {
    position: relative;
    background: linear-gradient(135deg, var(--bg-layer) 0%, var(--bg-base) 100%);
    border: 1px solid var(--border-mid);
    border-top: 2px solid var(--cyan-400);
    border-radius: var(--radius);
    padding: 2.2rem 2.8rem 2rem;
    margin-bottom: 2rem;
    overflow: hidden;
    box-shadow: var(--shadow), var(--glow-lg);
}
/* Orb decorativo superior-derecha */
.sf-header::before {
    content: '';
    position: absolute;
    top: -60px; right: -60px;
    width: 260px; height: 260px;
    border-radius: 50%;
    background: radial-gradient(circle, rgba(255,255,255,0.06) 0%, transparent 65%);
    pointer-events: none;
}
/* Línea de acento inferior-izquierda */
.sf-header::after {
    content: '';
    position: absolute;
    bottom: 0; left: 2.8rem;
    width: 4rem; height: 2px;
    background: linear-gradient(90deg, var(--cyan-400), transparent);
}
.sf-header h1 {
    font-size: 2.4rem;
    font-weight: 700;
    margin: 0 0 0.6rem;
    letter-spacing: -1.2px;
    line-height: 1.1;
    background: none;
    -webkit-background-clip: initial;
    -webkit-text-fill-color: var(--text-hi);
    background-clip: initial;
    color: var(--text-hi);
}
.sf-header p {
    font-size: 0.88rem;
    color: var(--text-md);
    margin: 0;
    font-weight: 400;
    letter-spacing: 0.2px;
    font-family: var(--font-mono);
}
.sf-version {
    position: absolute;
    top: 1.4rem; right: 1.8rem;
    font-family: var(--font-mono);
    font-size: 0.65rem;
    color: var(--cyan-400);
    background: rgba(255,255,255,0.06);
    border: 1px solid var(--border-mid);
    padding: 4px 10px;
    border-radius: 20px;
    letter-spacing: 0.8px;
    text-transform: uppercase;
}

/* Badges de etiqueta del header */
.sf-badge {
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 0.63rem;
    font-weight: 500;
    letter-spacing: 0.6px;
    padding: 3px 9px;
    border-radius: var(--radius-xs);
    margin-right: 6px;
    margin-top: 0.7rem;
    text-transform: uppercase;
    border: 1px solid;
}
.sf-badge-cyan  { color: var(--cyan-400);  border-color: var(--border-mid);       background: rgba(255,255,255,0.06); }
.sf-badge-ok    { color: var(--ok);         border-color: rgba(16,185,129,0.3);    background: rgba(16,185,129,0.07); }
.sf-badge-warn  { color: var(--warn);       border-color: rgba(245,158,11,0.3);    background: rgba(245,158,11,0.07); }

/* ══════════════════════════════════════════════════════════════════
   CARDS / CONTENEDORES
   ══════════════════════════════════════════════════════════════════ */
.sf-card {
    background: var(--bg-layer);
    border: 1px solid var(--border-soft);
    border-radius: var(--radius);
    padding: 1.3rem 1.6rem;
    margin-bottom: 1rem;
    box-shadow: var(--shadow);
    transition: border-color 0.25s ease, box-shadow 0.25s ease;
}
.sf-card:hover {
    border-color: var(--border-mid);
    box-shadow: var(--shadow), var(--glow-sm);
}

/* ══════════════════════════════════════════════════════════════════
   PILLS DE ESTADO
   ══════════════════════════════════════════════════════════════════ */
.pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 10px;
    border-radius: 20px;
    font-size: 0.7rem;
    font-weight: 600;
    letter-spacing: 0.4px;
    font-family: var(--font-mono);
}
.pill-ok   { background: rgba(16,185,129,0.12);  color: #34D399; border: 1px solid rgba(16,185,129,0.35); }
.pill-warn { background: rgba(245,158,11,0.11);  color: #FBBF24; border: 1px solid rgba(245,158,11,0.35); }
.pill-err  { background: rgba(244,63,94,0.11);   color: #FB7185; border: 1px solid rgba(244,63,94,0.35); }
.pill-cyan { background: rgba(255,255,255,0.06);  color: var(--cyan-300); border: 1px solid var(--border-mid); }

/* ══════════════════════════════════════════════════════════════════
   TIER BADGES (CAT / MED / GRD / MAS)
   ══════════════════════════════════════════════════════════════════ */
.tier {
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 0.62rem;
    font-weight: 600;
    letter-spacing: 0.8px;
    padding: 2px 7px;
    border-radius: var(--radius-xs);
    text-transform: uppercase;
    vertical-align: middle;
}
.tier-cat { color: var(--tier-cat); border: 1px solid var(--border-mid); background: rgba(255,255,255,0.05); }
.tier-med { color: var(--tier-med); border: 1px solid var(--border-mid); background: rgba(255,255,255,0.05); }
.tier-grd { color: var(--tier-grd); border: 1px solid rgba(251,146,60,0.35); background: rgba(251,146,60,0.09); }
.tier-mas { color: var(--tier-mas); border: 1px solid rgba(248,113,113,0.35); background: rgba(248,113,113,0.09); }

/* ══════════════════════════════════════════════════════════════════
   INDICADORES ANIMADOS
   ══════════════════════════════════════════════════════════════════ */
@keyframes pulse-ring {
    0%   { box-shadow: 0 0 0 0 var(--ok-glow); opacity: 1; }
    70%  { box-shadow: 0 0 0 7px transparent; opacity: 0.7; }
    100% { box-shadow: 0 0 0 0 transparent; opacity: 1; }
}
.live-dot {
    display: inline-block;
    width: 8px; height: 8px;
    border-radius: 50%;
    background: var(--ok);
    animation: pulse-ring 2.2s ease-in-out infinite;
    vertical-align: middle;
    margin-right: 6px;
}
.live-dot.off {
    background: var(--err);
    animation: none;
    opacity: 0.7;
}

/* ══════════════════════════════════════════════════════════════════
   MÉTRICAS
   ══════════════════════════════════════════════════════════════════ */
[data-testid="stMetric"] {
    background: var(--bg-layer) !important;
    border: 1px solid var(--border-soft) !important;
    border-radius: var(--radius-sm) !important;
    padding: 1rem 1.2rem !important;
    transition: border-color 0.2s ease;
}
[data-testid="stMetric"]:hover {
    border-color: var(--border-mid) !important;
}
[data-testid="stMetricLabel"] p {
    color: var(--text-md) !important;
    font-size: 0.68rem !important;
    font-family: var(--font-mono) !important;
    text-transform: uppercase;
    letter-spacing: 0.8px;
}
[data-testid="stMetricValue"] {
    color: var(--cyan-400) !important;
    font-weight: 700 !important;
    font-family: var(--font-mono) !important;
    font-size: 1.5rem !important;
    text-shadow: var(--glow-sm);
}
[data-testid="stMetricDelta"] {
    font-family: var(--font-mono) !important;
    font-size: 0.72rem !important;
}

/* ══════════════════════════════════════════════════════════════════
   BOTONES
   ══════════════════════════════════════════════════════════════════ */
.stButton > button {
    background: linear-gradient(135deg, #111827 0%, #1F2937 100%) !important;
    color: #FFFFFF !important;
    border: 1px solid var(--border-mid) !important;
    border-radius: var(--radius-sm) !important;
    font-family: var(--font) !important;
    font-weight: 600 !important;
    font-size: 0.82rem !important;
    letter-spacing: 0.4px;
    text-transform: uppercase;
    transition: all 0.22s ease !important;
    box-shadow: 0 2px 14px rgba(0,0,0,0.45) !important;
}
.stButton > button:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 6px 28px rgba(0,0,0,0.55) !important;
    border-color: var(--border-strong) !important;
}
.stButton > button:active {
    transform: translateY(0) !important;
}
/* Botones secundarios */
.stButton > button[kind="secondary"] {
    background: transparent !important;
    border-color: var(--border-mid) !important;
    color: var(--text-md) !important;
    box-shadow: none !important;
}
.stButton > button[kind="secondary"]:hover {
    background: rgba(255,255,255,0.05) !important;
    box-shadow: none !important;
}

/* ══════════════════════════════════════════════════════════════════
   INPUTS
   ══════════════════════════════════════════════════════════════════ */
[data-baseweb="select"] > div,
[data-baseweb="input"] > div {
    background: var(--bg-raised) !important;
    border-color: var(--border-mid) !important;
    border-radius: var(--radius-sm) !important;
    font-family: var(--font) !important;
    color: var(--text-hi) !important;
}
[data-baseweb="select"] > div:focus-within,
[data-baseweb="input"] > div:focus-within {
    border-color: var(--border-strong) !important;
    box-shadow: var(--glow-sm) !important;
}
/* Opciones del dropdown */
[data-baseweb="popover"] {
    background: var(--bg-float) !important;
    border: 1px solid var(--border-mid) !important;
    border-radius: var(--radius-sm) !important;
}
[role="option"] {
    font-family: var(--font) !important;
    color: var(--text-hi) !important;
    font-size: 0.85rem !important;
}
[role="option"]:hover {
    background: rgba(255,255,255,0.06) !important;
}
/* Tags multiselect */
[data-baseweb="tag"] {
    background: rgba(255,255,255,0.06) !important;
    border: 1px solid var(--border-mid) !important;
    border-radius: var(--radius-xs) !important;
    font-family: var(--font-mono) !important;
    font-size: 0.73rem !important;
    color: var(--cyan-300) !important;
}
/* Labels */
label, .css-zt5igj, [data-testid="stWidgetLabel"] {
    color: var(--text-md) !important;
    font-size: 0.8rem !important;
    font-weight: 500 !important;
    letter-spacing: 0.2px;
}

/* ══════════════════════════════════════════════════════════════════
   BARRA DE PROGRESO
   ══════════════════════════════════════════════════════════════════ */
.stProgress > div {
    background: rgba(255,255,255,0.06) !important;
    border-radius: 6px !important;
    height: 4px !important;
}
.stProgress > div > div {
    background: linear-gradient(90deg, var(--text-lo), var(--text-md), var(--text-lo)) !important;
    border-radius: 6px !important;
    box-shadow: 0 0 10px rgba(255,255,255,0.10) !important;
    transition: width 0.35s ease !important;
}

/* ══════════════════════════════════════════════════════════════════
   SIDEBAR
   ══════════════════════════════════════════════════════════════════ */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, var(--bg-layer) 0%, var(--bg-base) 100%) !important;
    border-right: 1px solid var(--border-soft) !important;
}
[data-testid="stSidebar"] .stMarkdown,
[data-testid="stSidebar"] .stMarkdown p,
[data-testid="stSidebar"] caption {
    color: var(--text-md) !important;
    font-size: 0.78rem;
}
[data-testid="stSidebar"] [data-testid="stMetric"] {
    background: rgba(255,255,255,0.03) !important;
}
[data-testid="stSidebar"] .stButton > button {
    background: rgba(255,255,255,0.04) !important;
    border-color: var(--border-soft) !important;
    color: var(--text-md) !important;
    box-shadow: none !important;
}
[data-testid="stSidebar"] .stButton > button:hover {
    background: rgba(255,255,255,0.06) !important;
    color: var(--text-hi) !important;
    box-shadow: none !important;
    transform: none !important;
}

/* ══════════════════════════════════════════════════════════════════
   TABS
   ══════════════════════════════════════════════════════════════════ */
[data-baseweb="tab-list"] {
    background: transparent !important;
    border-bottom: 1px solid var(--border-soft) !important;
    gap: 4px;
}
button[data-baseweb="tab"] {
    font-family: var(--font) !important;
    font-weight: 500 !important;
    font-size: 0.83rem !important;
    color: var(--text-lo) !important;
    letter-spacing: 0.3px;
    padding: 0.6rem 1.2rem !important;
    border-radius: var(--radius-sm) var(--radius-sm) 0 0 !important;
    transition: color 0.18s ease, background 0.18s ease !important;
}
button[data-baseweb="tab"]:hover {
    color: var(--text-md) !important;
    background: rgba(255,255,255,0.04) !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
    color: var(--cyan-400) !important;
    background: rgba(255,255,255,0.05) !important;
    border-bottom: 2px solid var(--cyan-400) !important;
}

/* ══════════════════════════════════════════════════════════════════
   DATAFRAME / TABLA
   ══════════════════════════════════════════════════════════════════ */
[data-testid="stDataFrame"] {
    border-radius: var(--radius-sm) !important;
    border: 1px solid var(--border-soft) !important;
    overflow: hidden;
    box-shadow: var(--shadow);
}

/* ══════════════════════════════════════════════════════════════════
   EXPANDER
   ══════════════════════════════════════════════════════════════════ */
[data-testid="stExpander"] {
    background: var(--bg-layer) !important;
    border: 1px solid var(--border-soft) !important;
    border-radius: var(--radius-sm) !important;
    box-shadow: none;
}
[data-testid="stExpander"]:hover {
    border-color: var(--border-mid) !important;
}
details > summary {
    font-family: var(--font) !important;
    font-size: 0.83rem !important;
    color: var(--text-md) !important;
}
details[open] > summary {
    color: var(--text-hi) !important;
}

/* ══════════════════════════════════════════════════════════════════
   ALERTAS / MESSAGES
   ══════════════════════════════════════════════════════════════════ */
[data-testid="stSuccess"] {
    background: rgba(16,185,129,0.08) !important;
    border-left: 3px solid var(--ok) !important;
    border-radius: 0 var(--radius-sm) var(--radius-sm) 0 !important;
    font-family: var(--font-mono) !important;
    font-size: 0.82rem !important;
}
[data-testid="stWarning"] {
    background: rgba(245,158,11,0.08) !important;
    border-left: 3px solid var(--warn) !important;
    border-radius: 0 var(--radius-sm) var(--radius-sm) 0 !important;
    font-family: var(--font-mono) !important;
    font-size: 0.82rem !important;
}
[data-testid="stError"] {
    background: rgba(244,63,94,0.08) !important;
    border-left: 3px solid var(--err) !important;
    border-radius: 0 var(--radius-sm) var(--radius-sm) 0 !important;
    font-family: var(--font-mono) !important;
    font-size: 0.82rem !important;
}
[data-testid="stInfo"] {
    background: rgba(255,255,255,0.05) !important;
    border-left: 3px solid var(--border-strong) !important;
    border-radius: 0 var(--radius-sm) var(--radius-sm) 0 !important;
    font-size: 0.82rem !important;
}

/* ══════════════════════════════════════════════════════════════════
   SPINNER / ESTADO CARGA
   ══════════════════════════════════════════════════════════════════ */
@keyframes spin-glow {
    0%   { transform: rotate(0deg);   filter: drop-shadow(0 0 5px var(--cyan-400)); }
    100% { transform: rotate(360deg); filter: drop-shadow(0 0 9px var(--cyan-300)); }
}
[data-testid="stSpinner"] > div {
    border-color: var(--border-mid) !important;
    border-top-color: var(--cyan-400) !important;
}

/* ══════════════════════════════════════════════════════════════════
   DIVIDER
   ══════════════════════════════════════════════════════════════════ */
hr {
    border: none !important;
    height: 1px !important;
    background: linear-gradient(90deg, transparent 0%, var(--border-mid) 30%, var(--border-mid) 70%, transparent 100%) !important;
    margin: 1.2rem 0 !important;
}

/* ══════════════════════════════════════════════════════════════════
   SCROLLBAR (Webkit)
   ══════════════════════════════════════════════════════════════════ */
::-webkit-scrollbar { width: 5px; height: 5px; }
::-webkit-scrollbar-track { background: var(--bg-base); }
::-webkit-scrollbar-thumb {
    background: var(--border-mid);
    border-radius: 10px;
}
::-webkit-scrollbar-thumb:hover { background: var(--cyan-500); }

/* ══════════════════════════════════════════════════════════════════
   ANIMACIONES
   ══════════════════════════════════════════════════════════════════ */
@keyframes fadeInUp {
    from { opacity: 0; transform: translateY(10px); }
    to   { opacity: 1; transform: translateY(0); }
}
.fade-in { animation: fadeInUp 0.45s ease forwards; }

@keyframes slide-right {
    from { opacity: 0; transform: translateX(-8px); }
    to   { opacity: 1; transform: translateX(0); }
}
.slide-in { animation: slide-right 0.35s ease forwards; }

/* ══════════════════════════════════════════════════════════════════
   FOOTER
   ══════════════════════════════════════════════════════════════════ */
.sf-footer {
    text-align: center;
    color: var(--text-lo);
    font-size: 0.66rem;
    font-family: var(--font-mono);
    padding: 1.2rem 0 0.8rem;
    margin-top: 2.5rem;
    border-top: 1px solid var(--border-soft);
    letter-spacing: 0.4px;
}
.sf-footer a { color: var(--cyan-600); text-decoration: none; }
.sf-footer a:hover { color: var(--cyan-400); }

/* ══════════════════════════════════════════════════════════════════
   SIDEBAR LOGO / BRAND
   ══════════════════════════════════════════════════════════════════ */
.sf-brand {
    text-align: center;
    padding: 1.2rem 0 0.8rem;
}
.sf-brand-icon {
    font-size: 2.4rem;
    display: block;
    filter: drop-shadow(0 0 14px rgba(255,255,255,0.10));
    margin-bottom: 0.3rem;
}
.sf-brand-label {
    font-family: var(--font);
    font-weight: 700;
    font-size: 0.9rem;
    letter-spacing: 0.6px;
    color: var(--cyan-400);
    text-transform: uppercase;
}
.sf-brand-sub {
    font-family: var(--font-mono);
    font-size: 0.62rem;
    color: var(--text-lo);
    letter-spacing: 0.5px;
    margin-top: 2px;
}

/* ══════════════════════════════════════════════════════════════════
   ESTADO LINE (barra de estado tier en procesamiento)
   ══════════════════════════════════════════════════════════════════ */
.status-line {
    display: flex;
    align-items: center;
    gap: 8px;
    font-family: var(--font-mono);
    font-size: 0.78rem;
    color: var(--text-md);
    padding: 6px 0;
}
.status-line .tabla-name { color: var(--text-hi); font-weight: 500; }
.status-line .chunk-val  { color: var(--text-lo); }

/* ══════════════════════════════════════════════════════════════════
   CAPTION / MARKDOWN SMALL
   ══════════════════════════════════════════════════════════════════ */
[data-testid="stCaptionContainer"] p,
.stCaption p {
    color: var(--text-lo) !important;
    font-size: 0.73rem !important;
    font-family: var(--font-mono) !important;
}

/* Headings dentro del cuerpo principal */
h3, h4 {
    color: var(--text-hi) !important;
    font-family: var(--font) !important;
    font-weight: 600 !important;
    letter-spacing: -0.3px;
}
h3 { font-size: 1.15rem !important; }
h4 { font-size: 0.95rem !important; }
</style>
"""
