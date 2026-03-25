"""
============================================================================
Archivo         : styles.py
Descripción     : Estilos CSS personalizados para la aplicación Reflex
Autor           : AI Agent / Oscar Fontana
Fecha           : 2026-02-19
Versión         : 1.0.0
Lenguaje        : Python 3.10+
Uso             : from reflex_app.styles import *
============================================================================
"""

import reflex as rx

# ============================================================================
# PALETA DE COLORES - Tonos celestes y grises según SKILL.MD
# ============================================================================
COLORS = {
    # Fondo principal
    "bg_primary": "#0f1419",
    "bg_secondary": "#1a1f2e",
    "bg_tertiary": "#252a3a",
    
    # Acentos celestes/cyan
    "accent_primary": "#00d4ff",
    "accent_secondary": "#00a8cc",
    "accent_tertiary": "#0088aa",
    
    # Grises
    "gray_50": "#f8fafc",
    "gray_100": "#f1f5f9",
    "gray_200": "#e2e8f0",
    "gray_300": "#cbd5e1",
    "gray_400": "#94a3b8",
    "gray_500": "#64748b",
    "gray_600": "#475569",
    "gray_700": "#334155",
    "gray_800": "#1e293b",
    "gray_900": "#0f172a",
    
    # Estados
    "success": "#10b981",
    "error": "#ef4444",
    "warning": "#f59e0b",
    "info": "#3b82f6",
}

# ============================================================================
# ESTILOS BASE
# ============================================================================
BASE_STYLE = {
    "font_family": "'Space Grotesk', 'Inter', system-ui, sans-serif",
    "background": COLORS["bg_primary"],
    "color": COLORS["gray_100"],
}

# ============================================================================
# ESTILOS DE COMPONENTES
# ============================================================================

# Botón primario
button_primary_style = {
    "background": f"linear-gradient(135deg, {COLORS['accent_primary']}, {COLORS['accent_secondary']})",
    "color": COLORS["gray_900"],
    "border_radius": "0.5rem",
    "padding": "0.75rem 1.5rem",
    "font_weight": "600",
    "transition": "all 0.3s ease",
    "cursor": "pointer",
    "_hover": {
        "transform": "translateY(-2px)",
        "box_shadow": f"0 10px 30px -10px {COLORS['accent_primary']}",
    }
}

# Botón secundario
button_secondary_style = {
    "background": "transparent",
    "color": COLORS["accent_primary"],
    "border": f"2px solid {COLORS['accent_primary']}",
    "border_radius": "0.5rem",
    "padding": "0.75rem 1.5rem",
    "font_weight": "600",
    "transition": "all 0.3s ease",
    "cursor": "pointer",
    "_hover": {
        "background": COLORS["accent_primary"],
        "color": COLORS["gray_900"],
    }
}

# Card contenedor
card_style = {
    "background": COLORS["bg_secondary"],
    "border_radius": "1rem",
    "padding": "1.5rem",
    "box_shadow": "0 4px 6px -1px rgb(0 0 0 / 0.3), 0 2px 4px -2px rgb(0 0 0 / 0.3)",
    "border": f"1px solid {COLORS['bg_tertiary']}",
}

# Sidebar
sidebar_style = {
    "background": COLORS["bg_secondary"],
    "border_right": f"1px solid {COLORS['bg_tertiary']}",
    "padding": "2rem 1.5rem",
    "height": "100vh",
    "position": "sticky",
    "top": "0",
}

# Header
header_style = {
    "background": f"linear-gradient(135deg, {COLORS['bg_secondary']}, {COLORS['bg_tertiary']})",
    "padding": "2rem",
    "border_bottom": f"1px solid {COLORS['accent_primary']}",
    "margin_bottom": "2rem",
}

# Select / Input
input_style = {
    "background": COLORS["bg_tertiary"],
    "border": f"1px solid {COLORS['gray_700']}",
    "border_radius": "0.5rem",
    "padding": "0.75rem",
    "color": COLORS["gray_100"],
    "transition": "all 0.3s ease",
    "_focus": {
        "border_color": COLORS["accent_primary"],
        "box_shadow": f"0 0 0 3px {COLORS['accent_primary']}33",
    }
}

# Progress bar
progress_style = {
    "background": COLORS["bg_tertiary"],
    "border_radius": "0.5rem",
    "overflow": "hidden",
}

# Alert
alert_success_style = {
    "background": f"{COLORS['success']}22",
    "border": f"1px solid {COLORS['success']}",
    "border_radius": "0.5rem",
    "padding": "1rem",
    "color": COLORS["success"],
}

alert_error_style = {
    "background": f"{COLORS['error']}22",
    "border": f"1px solid {COLORS['error']}",
    "border_radius": "0.5rem",
    "padding": "1rem",
    "color": COLORS["error"],
}

alert_warning_style = {
    "background": f"{COLORS['warning']}22",
    "border": f"1px solid {COLORS['warning']}",
    "border_radius": "0.5rem",
    "padding": "1rem",
    "color": COLORS["warning"],
}

alert_info_style = {
    "background": f"{COLORS['info']}22",
    "border": f"1px solid {COLORS['info']}",
    "border_radius": "0.5rem",
    "padding": "1rem",
    "color": COLORS["info"],
}

# Data Table
table_style = {
    "width": "100%",
    "border_collapse": "separate",
    "border_spacing": "0",
    "background": COLORS["bg_secondary"],
    "border_radius": "0.5rem",
    "overflow": "hidden",
}

table_header_style = {
    "background": COLORS["bg_tertiary"],
    "color": COLORS["accent_primary"],
    "font_weight": "600",
    "padding": "0.75rem",
    "text_align": "left",
    "border_bottom": f"2px solid {COLORS['accent_primary']}",
}

table_cell_style = {
    "padding": "0.75rem",
    "border_bottom": f"1px solid {COLORS['bg_tertiary']}",
}

# ============================================================================
# ANIMACIONES
# ============================================================================
ANIMATIONS = {
    "fade_in": """
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(10px); }
            to { opacity: 1; transform: translateY(0); }
        }
    """,
    "pulse": """
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
    """,
}

# ============================================================================
# CSS PERSONALIZADO
# ============================================================================
CUSTOM_CSS = """
/* Fuentes */
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&display=swap');

/* Scrollbar personalizado */
::-webkit-scrollbar {
    width: 10px;
    height: 10px;
}

::-webkit-scrollbar-track {
    background: #1a1f2e;
}

::-webkit-scrollbar-thumb {
    background: #00d4ff;
    border-radius: 5px;
}

::-webkit-scrollbar-thumb:hover {
    background: #00a8cc;
}

/* Animaciones */
""" + "\n".join(ANIMATIONS.values())
