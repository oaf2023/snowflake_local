# **SKIL_GRAL: Pipeline de Datos Maestro (SQL Server a Snowflake)**

## **1. Metadatos del Skill**

*   **Nombre del Skill:** PIPELINE_MAESTRO_ELT_SNOWFLAKE
*   **Objetivo:** Automatizar el ciclo completo de datos: extracción concurrente desde SQL Server, carga en capas LND/STG, enriquecimiento de campos (EAN), ejecución de reportes (SPs) y alertas multicanal.
*   **Sistemas Origen:** SQL Server (CHI, COL, ECU, PER).
*   **Sistema Destino:** Snowflake (Arquitectura Medallón: LND, STG, CNS).
*   **Referencia Técnica:** Basado en `app.py` (Modular) y `app_reportes_sql.py` (Enriquecimiento).

---

## **2. Arquitectura de 4 Etapas (ELT)**

Siguiendo la lógica de `SKILL_1.MD` y la implementación de `ETLAgent` en `app.py`:

1.  **EXTRACCIÓN (Download)**: Conexión mediante `pyodbc` con aislamiento `READ UNCOMMITTED`. Descarga de últimos 48 meses (configurable).
2.  **ATERRIZAJE (Landing)**: Carga de datos crudos en `DEV_LND._ERP_{PAIS}`. Rotación automática: tabla actual pasa a `{TABLA}_OLD`.
3.  **TRANSFORMACIÓN (Staging)**: Normalización de headers (UPPER, sin espacios) y **Enriquecimiento del campo EAN**. Carga en `DEV_STG.GNM_{PAIS}`.
4.  **CONSUMO (Consumption)**: Merge histórico en `DEV_CNS_{PAIS}.FACTURACION`. Detección de cambios y actualización sin pérdida de historia.

---

## **3. Resiliencia y Trazabilidad**

Implementación del sistema de `SKILL_2.MD`:

*   **Logging Estructurado**: Cada acción se registra como JSON (timestamp, nivel, país, mensaje).
*   **Decorador `@reintentar_conexion`**: 
    *   3 intentos máximo.
    *   Backoff exponencial (2s, 4s, 8s).
    *   Manejo de timeouts y bloqueos de base de datos.

---

## **4. Configuración y Temporalidad**

Gestión centralizada via `config_descargas.yaml` (`SKILL_3.MD`, `SKILL_4_1.MD`):

```yaml
configuracion_descargas:
  carga_inicial_meses: 48
  carga_incremental_meses: 6
  paises_objetivo: [CHI, COL, ECU, PER]
  alertar_cambios_historicos: true
```

---

## **5. Enriquecimiento Especializado (Campo EAN)**

Basado en la lógica de `app_reportes_sql.py` (Línea 219+):

El pipeline debe realizar un `LEFT JOIN` dinámico contra la tabla maestra de equivalencias de Genomma Lab:

*   **Origen**: `dbo.maeGC_ProductoEquiv` (SQL Server).
*   **Filtro**: `cEquivalencia = 'EAN12'` y `cPais = {COD_PAIS_ISO}`.
*   **Columna Destino**: `EAN`.
*   **Lógica**: Normalización de códigos (`RTRIM`) antes de la unión para asegurar un match del 100%.

---

## **6. Ejecución de Reportes y Notificaciones**

Integración de `SKILL_4.MD` y `SKILL_5.MD`:

*   **Stored Procedures (SPs)**: Una vez cargada la capa CNS, se disparan concurrentemente los SPs de validación y reportes mensuales.
*   **Alertas Multicanal**:
    *   **Slack/Teams**: Resumen rápido de éxito/error.
    *   **Email**: Reporte detallado de cambios detectados en la data histórica (Alertas de Integridad).

---

## **7. Reglas de Nomenclatura Estándar**

*   **Países**: CHI, COL, ECU, PER (Mayúsculas).
*   **Tablas**: Todo en MAYÚSCULAS, máximo 128 caracteres.
*   **Archivos**: `{TABLA_NORMALIZADA}_{TIMESTAMP}.csv`.

---

## **8. Ejemplo de Implementación Modular (Patrón Agentes)**

Inspirado en `app.py`:

```python
class MasterPipelineAgent:
    def __init__(self, sf_conn):
        self.sf = sf_conn
        self.logger = configurar_logger()

    @reintentar_conexion()
    def procesar_pais(self, cod_pais):
        # 1. Extraer + EAN (Lógica app_reportes_sql)
        df = self.extract_with_ean(cod_pais)
        # 2. Cargar Capas (LND -> STG -> CNS)
        self.load_medallion(df, cod_pais)
        # 3. SPs + Alertas
        self.finalize_and_notify(cod_pais)
```

---
**Guía de referencia**: [Antigravity Skills Doc](https://antigravity.google/docs/skills)
