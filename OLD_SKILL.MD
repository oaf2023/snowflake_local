# ═══════════════════════════════════════════════════════════
# SKILL.MD — Sistema de Diseño Visual · Genomma Data Factory
# Versión  : 2.0.0 · Fecha: 2026-02-26
# Stack    : Streamlit + HTML/CSS inline (sin frameworks externos)
# ═══════════════════════════════════════════════════════════

---

## 1 · DESIGN THINKING — Antes de escribir una sola línea

### Propósito de la interfaz
Panel de operación de datos para analistas / ingenieros.
Prioridades en orden: **Claridad → Velocidad de lectura → Identidad**.
El diseño debe comunicar control, precisión y modernidad sin abrumar.

### Posición estética
Oscuro, frío, preciso.
Inspiración: terminales de trading / dashboards aeroespaciales.
Sin sombras blandas ni gradientes infantiles. Líneas. Separadores. Datos en primer plano.

### Restricciones duras
- Solo HTML + CSS inyectado con `st.markdown(..., unsafe_allow_html=True)`.
- No usar frameworks externos (Bootstrap, Tailwind, etc.).
- Debe funcionar correctamente en Streamlit Cloud y local.
- Todos los estilos globales van en `ajuste/css_styles.py` (función `get_css()`).

---

## 2 · PALETA DE COLOR — Tokens obligatorios

Usar siempre estas variables CSS. **Nunca hardcodear hex directamente en componentes**.

```css
:root {
  /* ── Fondos ─────────────────────────────────────── */
  --bg-base      : #0D1117;   /* lienzo principal            */
  --bg-surface   : #161B22;   /* tarjetas, paneles, sidebar  */
  --bg-elevated  : #1C2330;   /* inputs, dropdowns abiertos  */
  --bg-overlay   : #21262D;   /* tooltips, popovers          */

  /* ── Acento — Cyan eléctrico ─────────────────────── */
  --accent-primary   : #22D3EE;   /* cyan 400 — CTA, activos      */
  --accent-secondary : #0EA5E9;   /* sky 500 — links, hover       */
  --accent-glow      : rgba(34, 211, 238, 0.15);
  --accent-border    : rgba(34, 211, 238, 0.35);

  /* ── Texto ───────────────────────────────────────── */
  --text-primary   : #E6EDF3;
  --text-secondary : #8B949E;
  --text-muted     : #484F58;
  --text-inverse   : #0D1117;

  /* ── Semáforo de estado ──────────────────────────── */
  --status-ok      : #3FB950;
  --status-warn    : #D29922;
  --status-error   : #F85149;
  --status-info    : #58A6FF;
  --status-neutral : #8B949E;

  /* ── Bordes ──────────────────────────────────────── */
  --border-default : #30363D;
  --border-subtle  : #21262D;

  /* ── Espaciado base (múltiplos de 4px) ──────────── */
  --sp-1 : 4px;  --sp-2 : 8px;  --sp-3 : 12px;
  --sp-4 : 16px; --sp-6 : 24px; --sp-8 : 32px;

  /* ── Radio de bordes ────────────────────────────── */
  --radius-sm : 4px;
  --radius-md : 8px;
  --radius-lg : 12px;
}
```

---

## 3 · TIPOGRAFÍA — Reglas exactas

| Rol                        | Familia            | Peso    | Tamaño ref |
|----------------------------|--------------------|---------|------------|
| Títulos H1                 | `Space Grotesk`    | 700     | 2.2rem     |
| Títulos H2/H3              | `Space Grotesk`    | 600     | 1.1–1.4rem |
| Cuerpo / labels            | `DM Sans`          | 400/500 | 0.95rem    |
| Numéricos / monospace      | `JetBrains Mono`   | 400/500 | 0.9rem     |
| Tags / badges              | `DM Sans`          | 600     | 0.75rem    |

```python
# En css_styles.py
GOOGLE_FONTS_URL = (
    "https://fonts.googleapis.com/css2?"
    "family=Space+Grotesk:wght@400;600;700"
    "&family=DM+Sans:wght@400;500;600"
    "&family=JetBrains+Mono:wght@400;500"
    "&display=swap"
)
```

**PROHIBIDO**: Arial, Roboto, Inter, Helvetica, fuentes de sistema.

---

## 4 · COMPONENTES — Especificaciones HTML/CSS

### 4.1 · Metric Card (KPI)
```html
<div class="metric-card">
  <span class="metric-label">FILAS CARGADAS</span>
  <span class="metric-value">133,323</span>
  <span class="metric-delta positive">+12.4 %</span>
</div>
```
```css
.metric-card {
  background: var(--bg-surface);
  border: 1px solid var(--border-default);
  border-top: 2px solid var(--accent-primary);
  border-radius: var(--radius-md);
  padding: var(--sp-4) var(--sp-6);
}
.metric-card:hover {
  border-color: var(--accent-border);
  box-shadow: 0 0 16px var(--accent-glow);
}
.metric-label { font-size: 0.72rem; font-weight: 600; letter-spacing: 0.1em;
                text-transform: uppercase; color: var(--text-secondary); }
.metric-value { font-family: 'JetBrains Mono', monospace; font-size: 2rem;
                color: var(--accent-primary); }
.metric-delta.positive { color: var(--status-ok); }
.metric-delta.negative { color: var(--status-error); }
```

### 4.2 · Status Badge
```html
<span class="badge badge-ok">OK</span>
<span class="badge badge-error">ERROR</span>
<span class="badge badge-warn">WARN</span>
<span class="badge badge-info">INFO</span>
```
```css
.badge { display: inline-flex; padding: 2px 8px; border-radius: var(--radius-sm);
  font-size: 0.7rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; }
.badge-ok    { background: rgba(63,185,80,.15);  color: var(--status-ok);    border: 1px solid rgba(63,185,80,.3);  }
.badge-error { background: rgba(248,81,73,.15);  color: var(--status-error); border: 1px solid rgba(248,81,73,.3);  }
.badge-warn  { background: rgba(210,153,34,.15); color: var(--status-warn);  border: 1px solid rgba(210,153,34,.3); }
.badge-info  { background: rgba(88,166,255,.15); color: var(--status-info);  border: 1px solid rgba(88,166,255,.3); }
```

### 4.3 · Tabla de datos
```css
.data-table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
.data-table thead tr { background: var(--bg-elevated);
                       border-bottom: 2px solid var(--accent-border); }
.data-table th { font-size: 0.72rem; font-weight: 600; letter-spacing: 0.08em;
                 text-transform: uppercase; color: var(--text-secondary);
                 padding: var(--sp-3) var(--sp-4); }
.data-table td { padding: var(--sp-2) var(--sp-4);
                 border-bottom: 1px solid var(--border-subtle); }
.data-table tbody tr:hover { background: var(--bg-elevated); }
```

### 4.4 · Panel de log de tabla
```css
.table-log-card {
  background: var(--bg-surface); border: 1px solid var(--border-default);
  border-left: 3px solid var(--border-default);
  border-radius: 0 var(--radius-md) var(--radius-md) 0;
  padding: var(--sp-3) var(--sp-4); margin-bottom: var(--sp-2);
}
.table-log-card.status-ok    { border-left-color: var(--status-ok);    }
.table-log-card.status-error { border-left-color: var(--status-error); }
.table-log-card.status-warn  { border-left-color: var(--status-warn);  }
.log-name { font-family: 'Space Grotesk', sans-serif; font-weight: 600; }
```

### 4.5 · Separador de sección
```html
<div class="section-divider"><span class="divider-label">● CATÁLOGO</span></div>
```
```css
.section-divider { display: flex; align-items: center; margin: var(--sp-6) 0 var(--sp-4); gap: var(--sp-3); }
.section-divider::after { content: ''; flex: 1; height: 1px;
  background: linear-gradient(to right, var(--border-default), transparent); }
.divider-label { font-size: 0.72rem; font-weight: 700; letter-spacing: 0.12em;
                 text-transform: uppercase; color: var(--text-secondary); white-space: nowrap; }
```

### 4.6 · Barra de progreso
```css
.progress-track { width: 100%; height: 4px; background: var(--bg-elevated); border-radius: 2px; overflow: hidden; }
.progress-fill { height: 100%;
  background: linear-gradient(90deg, var(--accent-secondary), var(--accent-primary));
  box-shadow: 0 0 8px var(--accent-glow);
  transition: width 0.5s cubic-bezier(0.16, 1, 0.3, 1); }
```

### 4.7 · Botones
```css
.btn { font-family: 'DM Sans', sans-serif; font-weight: 600; font-size: 0.88rem;
  padding: var(--sp-2) var(--sp-4); border-radius: var(--radius-sm);
  border: 1px solid transparent; cursor: pointer; transition: all 0.18s ease; }
.btn-primary  { background: var(--accent-primary); color: var(--text-inverse); }
.btn-primary:hover { filter: brightness(1.12); box-shadow: 0 0 16px var(--accent-glow); }
.btn-secondary { background: transparent; border-color: var(--border-default); color: var(--text-primary); }
.btn-secondary:hover { border-color: var(--accent-border); color: var(--accent-primary); }
.btn-danger { background: transparent; border-color: rgba(248,81,73,.4); color: var(--status-error); }
.btn-danger:hover { background: rgba(248,81,73,.1); border-color: var(--status-error); }
```

---

## 5 · MOTION — Microinteracciones

```css
@keyframes fadeSlideIn { from { opacity:0; transform: translateY(8px); } to { opacity:1; transform:translateY(0); } }
@keyframes pulse { 0%,100% { opacity:1; } 50% { opacity:0.45; } }
@keyframes glowPulse {
  0%,100% { box-shadow: 0 0 6px  var(--accent-glow); }
  50%      { box-shadow: 0 0 20px var(--accent-glow); }
}
.animate-in { animation: fadeSlideIn 0.3s cubic-bezier(0.16,1,0.3,1) forwards; }
.loading    { animation: pulse 1.4s ease-in-out infinite; }
.alert-glow { animation: glowPulse 2s ease-in-out infinite; }
```

**Reglas:** transición interactiva ≤ 220ms · entrada de contenido 280–350ms · easing: `cubic-bezier(0.16, 1, 0.3, 1)` · máx. 2 propiedades animadas simultáneas.

---

## 6 · CSS GLOBAL EN `css_styles.py` — Estructura requerida

```python
def get_css() -> str:
    return f"""
    <style>
    @import url('{GOOGLE_FONTS_URL}');

    :root {{ /* tokens del § 2 */ }}

    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body, [class*="css"] {{
        font-family: 'DM Sans', sans-serif;
        background: var(--bg-base); color: var(--text-primary);
    }}

    /* Streamlit main */
    .block-container {{ padding: 2rem 2.5rem 4rem !important; max-width: 100% !important; }}

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {{ background: var(--bg-surface);
        border-bottom: 1px solid var(--border-default); gap: 0; }}
    .stTabs [data-baseweb="tab"] {{ font-family: 'Space Grotesk', sans-serif;
        font-weight: 600; font-size: 0.82rem; letter-spacing: 0.05em;
        text-transform: uppercase; color: var(--text-secondary);
        padding: 0.6rem 1.2rem; border-bottom: 2px solid transparent; }}
    .stTabs [aria-selected="true"] {{
        color: var(--accent-primary) !important;
        border-bottom: 2px solid var(--accent-primary) !important; }}

    /* Inputs / Selectbox */
    .stSelectbox > div > div,
    .stTextInput > div > div > input {{
        background: var(--bg-elevated) !important;
        border: 1px solid var(--border-default) !important;
        border-radius: var(--radius-sm) !important;
        color: var(--text-primary) !important; }}
    .stSelectbox > div > div:hover,
    .stTextInput > div > div > input:focus {{
        border-color: var(--accent-border) !important;
        box-shadow: 0 0 0 2px var(--accent-glow) !important; }}

    /* Botones Streamlit */
    .stButton > button {{
        font-family: 'DM Sans', sans-serif !important; font-weight: 600 !important;
        background: transparent !important;
        border: 1px solid var(--border-default) !important;
        color: var(--text-primary) !important;
        border-radius: var(--radius-sm) !important;
        transition: all 0.18s ease !important; }}
    .stButton > button:hover {{
        border-color: var(--accent-border) !important;
        color: var(--accent-primary) !important;
        box-shadow: 0 0 10px var(--accent-glow) !important; }}

    /* Scrollbar */
    ::-webkit-scrollbar {{ width: 6px; height: 6px; }}
    ::-webkit-scrollbar-track {{ background: var(--bg-surface); }}
    ::-webkit-scrollbar-thumb {{ background: var(--border-default); border-radius: 3px; }}
    ::-webkit-scrollbar-thumb:hover {{ background: var(--text-muted); }}
    </style>
    """
```

---

## 7 · COMPOSICIÓN ESPACIAL

- **Sistema de 4px**: todos los paddings/margins son múltiplos de 4px. Sin excepciones.
- **Sidebar**: 240px fijo · `--bg-surface` · borde derecho `1px solid --border-default`.
- **Densidad**: máxima información visible sin scroll lateral; fuente monospace pequeña en tablas.
- **Jerarquía**: H1 → sección → tarjeta → dato; cada nivel reduce peso visual ~20%.
- **Línea de acento**: un solo `border-top: 2px solid var(--accent-primary)` por vista para anclar atención.

---

## 8 · PROHIBICIONES ABSOLUTAS

| ❌ Nunca                                  | ✅ En cambio                                       |
|-------------------------------------------|----------------------------------------------------|
| Fondos blancos o grises claros            | `--bg-base / --bg-surface / --bg-elevated`         |
| Arial, Roboto, Inter, Helvetica           | Space Grotesk · DM Sans · JetBrains Mono           |
| `box-shadow: 2px 2px 5px gray`            | Sombras con `var(--accent-glow)`                   |
| Colores de estado hardcodeados `#28a745`  | `var(--status-ok)` / `var(--status-error)` etc.    |
| `border-radius > 8px` en botones/inputs  | `var(--radius-sm)` = 4px / `--radius-md` = 8px     |
| Padding aleatorio (13px, 7px, 22px)       | Siempre múltiplos de 4px via `--sp-*`              |

---

## 9 · CHECKLIST PRE-ENTREGA

- [ ] Todos los colores son tokens `--var-*`
- [ ] Fuentes: Space Grotesk / DM Sans / JetBrains Mono
- [ ] Espaciados: múltiplos de 4px
- [ ] Estados usan semáforo estándar `--status-*`
- [ ] Transiciones ≤ 220ms con cubic-bezier
- [ ] Sin frameworks externos
- [ ] Legible al 80% de ancho de pantalla
