"""
============================================================================
Archivo         : etl.py
Descripción     : Aplicación principal Reflex - Snowflake Data Factory
Autor           : AI Agent / Oscar Fontana
Fecha           : 2026-02-19
Versión         : 1.0.0 (Prototipo)
Lenguaje        : Python 3.11
Uso             : reflex run
============================================================================
"""

import reflex as rx
from .state import ETLState
from .styles import *


def header() -> rx.Component:
    """
    Renderizar header de la aplicación.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    """
    return rx.box(
        rx.hstack(
            rx.heading(
                "❄️ Snowflake Data Factory",
                size="9",
                weight="bold",
                background_image=f"linear-gradient(90deg, {COLORS['accent_primary']}, {COLORS['accent_secondary']})",
                background_clip="text",
            ),
            rx.spacer(),
            rx.badge(
                "v1.0.0 Prototipo",
                color_scheme="cyan",
                size="2",
            ),
            width="100%",
            align_items="center",
        ),
        rx.text(
            "ETL Completo LND → STG → CNS  •  Versión Reflex",
            size="2",
            color=COLORS["gray_400"],
            margin_top="0.5rem",
        ),
        style=header_style,
    )


def sidebar() -> rx.Component:
    """
    Renderizar barra lateral con controles.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    """
    return rx.box(
        # Logo/Título
        rx.heading(
            "Configuración",
            size="6",
            color=COLORS["accent_primary"],
            margin_bottom="1.5rem",
        ),
        
        # Selector de país
        rx.vstack(
            rx.text(
                "🌎 País",
                size="2",
                weight="bold",
                color=COLORS["gray_300"],
            ),
            rx.select(
                ETLState.paises_disponibles,
                value=ETLState.pais_seleccionado,
                on_change=ETLState.seleccionar_pais,
                width="100%",
            ),
            width="100%",
            spacing="2",
            margin_bottom="1.5rem",
        ),
        
        # Selector de tabla
        rx.vstack(
            rx.text(
                "📊 Tabla",
                size="2",
                weight="bold",
                color=COLORS["gray_300"],
            ),
            rx.select(
                ETLState.tablas_disponibles,
                value=ETLState.tabla_seleccionada,
                on_change=ETLState.seleccionar_tabla,
                width="100%",
            ),
            width="100%",
            spacing="2",
            margin_bottom="2rem",
        ),
        
        # Botones de prueba de conexión
        rx.vstack(
            rx.heading(
                "Conexiones",
                size="5",
                color=COLORS["accent_primary"],
                margin_bottom="1rem",
            ),
            
            # Snowflake
            rx.button(
                rx.hstack(
                    rx.icon(
                        "database",
                        size=16,
                    ),
                    rx.text("Probar Snowflake"),
                    spacing="2",
                ),
                on_click=ETLState.probar_conexion_snowflake,
                width="100%",
                loading=ETLState.loading,
                color_scheme="cyan",
            ),
            
            rx.cond(
                ETLState.conectado_snowflake,
                rx.text(
                    "✅ Conectado",
                    size="1",
                    color=COLORS["success"],
                ),
                rx.text(
                    "⚠️ No conectado",
                    size="1",
                    color=COLORS["gray_500"],
                ),
            ),
            
            # SQL Server
            rx.button(
                rx.hstack(
                    rx.icon(
                        "server",
                        size=16,
                    ),
                    rx.text("Probar SQL Server"),
                    spacing="2",
                ),
                on_click=ETLState.probar_conexion_mssql,
                width="100%",
                loading=ETLState.loading,
                variant="outline",
                color_scheme="cyan",
                margin_top="0.5rem",
            ),
            
            rx.cond(
                ETLState.conectado_mssql,
                rx.text(
                    "✅ Conectado",
                    size="1",
                    color=COLORS["success"],
                ),
                rx.text(
                    "⚠️ No conectado",
                    size="1",
                    color=COLORS["gray_500"],
                ),
            ),
            
            width="100%",
            spacing="2",
        ),
        
        width="300px",
        style=sidebar_style,
    )


def alert_message() -> rx.Component:
    """
    Renderizar mensaje de alerta condicional.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    """
    return rx.cond(
        ETLState.mostrar_mensaje,
        rx.callout(
            rx.hstack(
                rx.text(ETLState.mensaje),
                rx.spacer(),
                rx.icon_button(
                    rx.icon("x", size=16),
                    on_click=ETLState.cerrar_mensaje,
                    size="1",
                    variant="ghost",
                ),
                width="100%",
                align_items="center",
            ),
            color_scheme=rx.cond(
                ETLState.mensaje_tipo == "success",
                "green",
                rx.cond(
                    ETLState.mensaje_tipo == "error",
                    "red",
                    rx.cond(
                        ETLState.mensaje_tipo == "warning",
                        "orange",
                        "blue",
                    ),
                ),
            ),
            width="100%",
            margin_bottom="1rem",
        ),
    )


def data_table() -> rx.Component:
    """
    Renderizar tabla de datos con paginación.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    """
    return rx.cond(
        ETLState.mostrar_preview & (ETLState.total_filas > 0),
        rx.box(
            # Header con título y totales
            rx.hstack(
                rx.heading(
                    "👀 Vista Previa",
                    size="6",
                ),
                rx.spacer(),
                rx.badge(
                    f"{ETLState.total_filas:,} filas totales",
                    color_scheme="cyan",
                    size="2",
                ),
                width="100%",
                align_items="center",
                margin_bottom="1rem",
            ),
            
            # Tabla de datos - Condicional para verificar si hay datos
            rx.cond(
                ETLState.resultado_tabla.length() > 0,
                rx.box(
                    rx.foreach(
                        ETLState.datos_paginados,
                        lambda row: rx.box(
                            rx.text(str(row), size="1", color=COLORS["gray_300"]),
                            padding="0.5rem",
                            border_bottom=f"1px solid {COLORS['gray_700']}",
                        )
                    ),
                    border=f"1px solid {COLORS['gray_700']}",
                    border_radius="8px",
                    overflow="auto",
                    max_height="500px",
                ),
                rx.text(
                    "No hay datos para mostrar",
                    color=COLORS["gray_500"],
                    text_align="center",
                    padding="2rem",
                ),
            ),
            
            # Controles de paginación
            rx.hstack(
                rx.button(
                    "«",
                    on_click=ETLState.ir_a_primera_pagina,
                    disabled=~ETLState.puede_pagina_anterior,
                    size="2",
                ),
                rx.button(
                    "‹",
                    on_click=ETLState.pagina_anterior,
                    disabled=~ETLState.puede_pagina_anterior,
                    size="2",
                ),
                rx.text(
                    f"Página {ETLState.pagina_actual} de {ETLState.total_paginas}",
                    size="2",
                    color=COLORS["gray_400"],
                ),
                rx.button(
                    "›",
                    on_click=ETLState.pagina_siguiente,
                    disabled=~ETLState.puede_pagina_siguiente,
                    size="2",
                ),
                rx.button(
                    "»",
                    on_click=ETLState.ir_a_ultima_pagina,
                    disabled=~ETLState.puede_pagina_siguiente,
                    size="2",
                ),
                width="100%",
                justify_content="center",
                spacing="2",
                margin_top="1rem",
            ),
            
            style=card_style,
            margin_top="1.5rem",
        ),
    )


def main_content() -> rx.Component:
    """
    Renderizar contenido principal.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    """
    return rx.box(
        # Mensajes de alerta
        alert_message(),
        
        # Card de descarga
        rx.box(
            rx.heading(
                "📥 Descarga de Tabla",
                size="7",
                margin_bottom="1rem",
            ),
            
            rx.text(
                f"País: {ETLState.pais_seleccionado} • Tabla: {ETLState.tabla_seleccionada}",
                size="2",
                color=COLORS["gray_400"],
                margin_bottom="1.5rem",
            ),
            
            # Botón de descarga
            rx.button(
                rx.hstack(
                    rx.icon(
                        "download",
                        size=20,
                    ),
                    rx.text("Iniciar Descarga"),
                    spacing="2",
                ),
                on_click=ETLState.descargar_tabla,
                size="4",
                loading=ETLState.loading,
                color_scheme="cyan",
            ),
            
            # Progress bar
            rx.cond(
                ETLState.loading,
                rx.vstack(
                    rx.text(
                        ETLState.progress_text,
                        size="2",
                        color=COLORS["gray_400"],
                    ),
                    rx.progress(
                        value=ETLState.progress,
                        max=100,
                        width="100%",
                        color_scheme="cyan",
                    ),
                    rx.text(
                        f"{ETLState.progress}%",
                        size="2",
                        color=COLORS["accent_primary"],
                        weight="bold",
                    ),
                    width="100%",
                    spacing="2",
                    margin_top="1rem",
                ),
            ),
            
            style=card_style,
        ),
        
        # Tabla de datos
        data_table(),
        
        padding="2rem",
        width="100%",
    )


def index() -> rx.Component:
    """
    Página principal de la aplicación.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    """
    return rx.box(
        # Header
        header(),
        
        # Layout principal
        rx.hstack(
            # Sidebar
            sidebar(),
            
            # Contenido principal
            main_content(),
            
            spacing="0",
            width="100%",
        ),
        
        background=COLORS["bg_primary"],
        min_height="100vh",
    )


# ============================================================================
# CONFIGURACIÓN DE LA APP
# ============================================================================
app = rx.App(
    theme=rx.theme(
        appearance="dark",
        accent_color="cyan",
        gray_color="slate",
        radius="medium",
    ),
)

app.add_page(index, route="/", title="Snowflake Data Factory")
