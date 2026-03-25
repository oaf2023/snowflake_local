"""
============================================================================
Archivo         : state.py
Descripción     : State class principal de la aplicación Reflex
Autor           : AI Agent / Oscar Fontana
Fecha           : 2026-02-19
Versión         : 1.0.0
Lenguaje        : Python 3.11
Uso             : from .state import ETLState
Conexiones      : ConnectionAgent, ETLAgent
Ingesta         : Eventos de UI (clicks, selecciones)
Devolución      : Actualiza estado de la aplicación (render reactivo)
============================================================================
"""

import reflex as rx
import logging
from typing import Optional, List, Dict, Any
import pandas as pd

from .config import PAISES_CONFIG, TABLAS_DISPONIBLES
from .agents.connection_agent import ConnectionAgent

logger = logging.getLogger(__name__)


class ETLState(rx.State):
    """
    State principal de la aplicación ETL.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Conexiones  : ConnectionAgent, ETLAgent (a implementar)
    """
    
    # ========================================================================
    # ATRIBUTOS DE ESTADO
    # ========================================================================
    
    # Selecciones del usuario
    pais_seleccionado: str = "CHILE"
    tabla_seleccionada: str = "RM00101"
    
    # Estado de carga y progreso
    loading: bool = False
    progress: int = 0
    progress_text: str = ""
    
    # Resultados
    resultado_tabla: List[Dict[str, Any]] = []
    total_filas: int = 0
    
    # Mensajes
    mensaje: str = ""
    mensaje_tipo: str = ""  # success, error, warning, info
    mostrar_mensaje: bool = False
    
    # Conexiones (información de estado)
    conectado_snowflake: bool = False
    conectado_mssql: bool = False
    mensaje_conexion_sf: str = ""
    mensaje_conexion_sql: str = ""
    
    # Vista previa de datos
    mostrar_preview: bool = False
    pagina_actual: int = 1
    filas_por_pagina: int = 10
    
    # ========================================================================
    # PROPIEDADES COMPUTADAS
    # ========================================================================
    
    @rx.var
    def paises_disponibles(self) -> List[str]:
        """Lista de países disponibles."""
        return list(PAISES_CONFIG.keys())
    
    @rx.var
    def tablas_disponibles(self) -> List[str]:
        """Lista de tablas disponibles."""
        return TABLAS_DISPONIBLES
    
    @rx.var
    def total_paginas(self) -> int:
        """Calcular total de páginas para paginación."""
        if self.total_filas == 0:
            return 1
        return (self.total_filas + self.filas_por_pagina - 1) // self.filas_por_pagina
    
    @rx.var
    def datos_paginados(self) -> List[Dict[str, Any]]:
        """Obtener datos de la página actual."""
        inicio = (self.pagina_actual - 1) * self.filas_por_pagina
        fin = inicio + self.filas_por_pagina
        return self.resultado_tabla[inicio:fin]
    
    @rx.var
    def puede_pagina_anterior(self) -> bool:
        """Verificar si puede ir a página anterior."""
        return self.pagina_actual > 1
    
    @rx.var
    def puede_pagina_siguiente(self) -> bool:
        """Verificar si puede ir a página siguiente."""
        return self.pagina_actual < self.total_paginas
    
    # ========================================================================
    # EVENTOS - SELECCIONES
    # ========================================================================
    
    def seleccionar_pais(self, nuevo_pais: str):
        """
        Cambiar país seleccionado.
        
        Versión     : 1.0.0
        Fecha       : 2026-02-19
        Ingesta     : nuevo_pais (str)
        """
        self.pais_seleccionado = nuevo_pais
        logger.info(f"País seleccionado: {nuevo_pais}")
        # Resetear conexión SQL
        self.conectado_mssql = False
        self.mensaje_conexion_sql = ""
    
    def seleccionar_tabla(self, nueva_tabla: str):
        """
        Cambiar tabla seleccionada.
        
        Versión     : 1.0.0
        Fecha       : 2026-02-19
        Ingesta     : nueva_tabla (str)
        """
        self.tabla_seleccionada = nueva_tabla
        logger.info(f"Tabla seleccionada: {nueva_tabla}")
    
    # ========================================================================
    # EVENTOS - PAGINACIÓN
    # ========================================================================
    
    def pagina_anterior(self):
        """Ir a página anterior."""
        if self.puede_pagina_anterior:
            self.pagina_actual -= 1
    
    def pagina_siguiente(self):
        """Ir a página siguiente."""
        if self.puede_pagina_siguiente:
            self.pagina_actual += 1
    
    def ir_a_primera_pagina(self):
        """Ir a primera página."""
        self.pagina_actual = 1
    
    def ir_a_ultima_pagina(self):
        """Ir a última página."""
        self.pagina_actual = self.total_paginas
    
    # ========================================================================
    # EVENTOS - MENSAJES
    # ========================================================================
    
    def mostrar_success(self, mensaje: str):
        """Mostrar mensaje de éxito."""
        self.mensaje = mensaje
        self.mensaje_tipo = "success"
        self.mostrar_mensaje = True
    
    def mostrar_error(self, mensaje: str):
        """Mostrar mensaje de error."""
        self.mensaje = mensaje
        self.mensaje_tipo = "error"
        self.mostrar_mensaje = True
    
    def mostrar_warning(self, mensaje: str):
        """Mostrar mensaje de advertencia."""
        self.mensaje = mensaje
        self.mensaje_tipo = "warning"
        self.mostrar_mensaje = True
    
    def mostrar_info(self, mensaje: str):
        """Mostrar mensaje informativo."""
        self.mensaje = mensaje
        self.mensaje_tipo = "info"
        self.mostrar_mensaje = True
    
    def cerrar_mensaje(self):
        """Cerrar mensaje."""
        self.mostrar_mensaje = False
    
    # ========================================================================
    # EVENTOS - CONEXIONES
    # ========================================================================
    
    async def probar_conexion_snowflake(self):
        """
        Probar conexión a Snowflake.
        
        Versión     : 1.0.0
        Fecha       : 2026-02-19
        Conexiones  : ConnectionAgent.test_connection_snowflake()
        """
        self.loading = True
        self.progress_text = "Probando conexión a Snowflake..."
        yield
        
        try:
            exito, mensaje = ConnectionAgent.test_connection_snowflake(self.pais_seleccionado)
            self.conectado_snowflake = exito
            self.mensaje_conexion_sf = mensaje
            
            if exito:
                self.mostrar_success(f"✅ {mensaje}")
            else:
                self.mostrar_error(f"❌ {mensaje}")
        except Exception as e:
            self.conectado_snowflake = False
            self.mensaje_conexion_sf = str(e)
            self.mostrar_error(f"❌ Error: {str(e)}")
        finally:
            self.loading = False
            self.progress_text = ""
            yield
    
    async def probar_conexion_mssql(self):
        """
        Probar conexión a SQL Server.
        
        Versión     : 1.0.0
        Fecha       : 2026-02-19
        Conexiones  : ConnectionAgent.test_connection_mssql()
        """
        self.loading = True
        self.progress_text = f"Probando conexión a SQL Server ({self.pais_seleccionado})..."
        yield
        
        try:
            exito, mensaje = ConnectionAgent.test_connection_mssql(self.pais_seleccionado)
            self.conectado_mssql = exito
            self.mensaje_conexion_sql = mensaje
            
            if exito:
                self.mostrar_success(f"✅ {mensaje}")
            else:
                self.mostrar_error(f"❌ {mensaje}")
        except Exception as e:
            self.conectado_mssql = False
            self.mensaje_conexion_sql = str(e)
            self.mostrar_error(f"❌ Error: {str(e)}")
        finally:
            self.loading = False
            self.progress_text = ""
            yield
    
    # ========================================================================
    # EVENTOS - ETL (Placeholder - se implementará con ETLAgent)
    # ========================================================================
    
    async def descargar_tabla(self):
        """
        Descargar tabla desde SQL Server (placeholder).
        Será implementado con ETLAgent.
        
        Versión     : 1.0.0
        Fecha       : 2026-02-19
        Conexiones  : ETLAgent.download_table() [a implementar]
        """
        self.loading = True
        self.progress = 0
        self.progress_text = f"Descargando {self.tabla_seleccionada} desde {self.pais_seleccionado}..."
        self.resultado_tabla = []
        self.total_filas = 0
        self.mostrar_preview = False
        yield
        
        try:
            # Placeholder - será reemplazado por ETLAgent
            import asyncio
            for i in range(0, 101, 20):
                self.progress = i
                await asyncio.sleep(0.5)
                yield
            
            # Simular datos de ejemplo
            self.resultado_tabla = [
                {"COLUMNA_1": f"Valor {i}", "COLUMNA_2": i * 100}
                for i in range(1, 51)
            ]
            self.total_filas = len(self.resultado_tabla)
            self.mostrar_preview = True
            self.pagina_actual = 1
            
            self.mostrar_success(f"✅ Tabla descargada: {self.total_filas:,} filas")
            
        except Exception as e:
            logger.error(f"Error descargando tabla: {str(e)}")
            self.mostrar_error(f"❌ Error: {str(e)}")
        finally:
            self.loading = False
            self.progress = 0
            self.progress_text = ""
            yield
    
    def toggle_preview(self):
        """Alternar visualización de preview."""
        self.mostrar_preview = not self.mostrar_preview
