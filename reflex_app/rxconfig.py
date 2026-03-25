"""
============================================================================
Archivo         : rxconfig.py
Descripción     : Configuración principal de la aplicación Reflex
Autor           : AI Agent / Oscar Fontana
Fecha           : 2026-02-19
Versión         : 1.0.0
Lenguaje        : Python 3.10+
Uso             : Configuración automática al ejecutar 'reflex run'
============================================================================
"""

import reflex as rx

class ReflexConfig(rx.Config):
    """Configuración de la aplicación Reflex ETL."""
    
    # Nombre de la aplicación (debe coincidir con el nombre del archivo principal)
    app_name = "etl"
    
    # Puerto de desarrollo
    port = 3000
    
    # Modo de desarrollo
    env = rx.Env.DEV
    
    # Backend API
    api_url = "http://localhost:8000"
    
    # Frontend
    frontend_port = 3000
    backend_port = 8000
    
    # Tema
    theme = rx.theme(
        appearance="dark",
        accent_color="cyan",
        gray_color="slate",
        radius="medium",
    )

config = ReflexConfig()
