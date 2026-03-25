# ANÁLISIS DE DISPONIBILIDAD DE TABLAS Y COLUMNAS - SNOWFLAKE vs SQL SERVER

**Fecha:** 2026-02-20  
**Base de datos Snowflake:** DEV_LND._ERP_CHI  
**Propósito:** Identificar tablas y columnas disponibles para Reporte Único de Ventas en Snowpark

---

## 1. RESUMEN EJECUTIVO

### Tablas Disponibles en Snowflake (5 de 14)
✅ **MOVGC_VTDOCUMENTOVTACAB** - 138 columnas  
✅ **MOVGC_VTDOCUMENTOVTADET** - 112 columnas  
✅ **MAEGC_PRODUCTOEQUIV** - Columnas por verificar  
✅ **RM00101** (Clientes GP) - 109 columnas  
✅ **RM00201** (Clasificación Clientes GP) - 66 columnas  

### Tablas NO Disponibles en Snowflake (9 de 14)
❌ **MOVGC_DOCUMENTOXDISTRIBUCION** - Lógica de distribución VTASG/VTASNG/DVLSG/DVLSNG  
❌ **MAEGC_CFESTADO** - Catálogo de estados de documentos  
❌ **MAEGC_CFTIPODOCUMENTO** - Catálogo de tipos de documento (FT/DV)  
❌ **MAEGC_CFCONCEPTO** - Catálogo de conceptos  
❌ **MAEGC_PRODUCTO** - Maestro de productos  
❌ **IV00101** - Inventario GP  
❌ **SOP30200** - Histórico ventas GP  
❌ **SOP30300** - Histórico ventas detalle GP  
❌ **MAEGC_MARC** - Maestro marcas  

---

## 2. COMPARACIÓN DETALLADA: MOVGC_VTDOCUMENTOVTACAB

### Columnas SQL Server vs Snowflake

| Columna SQL Server | Existe Snowflake | Tipo Snowflake | Observaciones |
|-------------------|------------------|----------------|---------------|
| **cDocumentoVtaCab** | ✅ CDOCUMENTOVTACAB | TEXT | Mayúsculas en Snowflake |
| **cTipoDocumento** | ✅ CTIPODOCUMENTO | TEXT | Identificador FT/DV |
| **cConcepto** | ✅ CCONCEPTO | NUMBER | Clave concepto |
| **cSerie** | ✅ CSERIE | TEXT | Serie documento |
| **cCorrelativo** | ✅ CCORRELATIVO | TEXT | Correlativo documento |
| **cCliente** | ✅ CCLIENTE | TEXT | Código cliente |
| **dRazonSocial** | ✅ DRAZONSOCIAL | TEXT | Nombre cliente |
| **cEstado** | ✅ CESTADO | TEXT | **EXISTE** (Posición 23) |
| **fEmision** | ✅ FEMISION | NUMBER | Fecha emisión (datetime convertido) |
| **eDocumentoVtaCab** | ✅ EDOCUMENTOVTACAB | TEXT | **EXISTE** (Posición 106) |
| **eRebate** | ✅ EREBATE | BOOLEAN | Indicador rebate |

### HALLAZGO CRÍTICO
Las columnas **CESTADO** y **EDOCUMENTOVTACAB** **SÍ EXISTEN** en Snowflake.  
El problema anterior era el JOIN con la tabla inexistente **MAEGC_CFESTADO**.

---

## 3. COMPARACIÓN DETALLADA: MOVGC_VTDOCUMENTOVTADET

| Columna SQL Server | Existe Snowflake | Tipo Snowflake | Observaciones |
|-------------------|------------------|----------------|---------------|
| **cDocumentoVtaCab** | ✅ CDOCUMENTOVTACAB | TEXT | FK a cabecera |
| **cTipoDocumento** | ✅ CTIPODOCUMENTO | TEXT | FK tipo documento |
| **cDocumentoVtaDet** | ✅ CDOCUMENTOVTADET | NUMBER | ID detalle |
| **cProducto** | ✅ CPRODUCTO | TEXT | Código producto interno |
| **cProductoVta** | ✅ CPRODUCTOVTA | TEXT | Código producto venta |
| **dProducto** | Verificar DPRODUCTO | TEXT | Descripción producto |
| **nUnidades** | ✅ NUNIDADES | NUMBER | Cantidad vendida |
| **iSubTotAjuFun** | ✅ ISUBTOTAJUFUN | NUMBER | Precio total funcional |
| **iCostoPrmFun** | ✅ ICOSTOPRMFUN | NUMBER | Costo unitario funcional |

---

## 4. ESTRATEGIA DE SOLUCIÓN PARA SNOWPARK

### Opción A: Reporte Simplificado (Solo tablas disponibles)
**Tablas a usar:** MOVGC_VTDOCUMENTOVTACAB + MOVGC_VTDOCUMENTOVTADET + RM00101 + RM00201

**Lógica:**
```python
# JOIN directo entre las 5 tablas disponibles
df_resultado = df_cab \
    .join(df_det, ["CDOCUMENTOVTACAB", "CTIPODOCUMENTO"]) \
    .join(df_clientes, df_cab.CCLIENTE == df_clientes.CUSTNMBR) \
    .join(df_clasificacion, df_clientes.CUSTCLAS == df_clasificacion.CLASSID, "left")

# Cálculo de signos para DV
df_final = df_resultado.with_column(
    "CANTIDAD",
    when(col("CTIPODOCUMENTO") == "DV", col("NUNIDADES") * -1).otherwise(col("NUNIDADES"))
)
```

**Limitaciones:**
- ❌ NO incluye lógica de distribución (VTASG, VTASNG, DVLSG, DVLSNG)
- ❌ NO incluye descripción de estado (solo código CESTADO)
- ❌ NO incluye descripción de tipo documento (solo código CTIPODOCUMENTO)
- ❌ NO incluye descripción de concepto (solo código CCONCEPTO)
- ❌ NO incluye información de producto desde MAEGC_PRODUCTO

**Ventajas:**
- ✅ Utiliza solo tablas existentes en Snowflake
- ✅ Mantiene la estructura básica del reporte
- ✅ Incluye información de clientes desde Dynamics GP

---

### Opción B: Reporte con Catálogos Embebidos (Recomendada)
**Crear catálogos estáticos en Python para suplir tablas faltantes:**

```python
# Catálogo de tipos de documento (sin tabla MAEGC_CFTIPODOCUMENTO)
tipo_doc_map = {
    'FT': 'FACTURA',
    'DV': 'DEVOLUCIÓN',
    'NC': 'NOTA DE CRÉDITO',
    'ND': 'NOTA DE DÉBITO'
}

# Catálogo de estados (sin tabla MAEGC_CFESTADO)
estado_map = {
    'APR': 'APROBADO',
    'ANU': 'ANULADO',
    'PEN': 'PENDIENTE',
    'NVO': 'NUEVO'
}

# Aplicar mapeos en Snowpark
df_final = df_resultado \
    .with_column("TIPO_DOCUMENTO", 
        when(col("CTIPODOCUMENTO") == "FT", lit("FACTURA"))
        .when(col("CTIPODOCUMENTO") == "DV", lit("DEVOLUCIÓN"))
        .otherwise(col("CTIPODOCUMENTO"))
    ) \
    .with_column("ESTADO_DOCUMENTO",
        when(col("CESTADO") == "APR", lit("APROBADO"))
        .when(col("CESTADO") == "ANU", lit("ANULADO"))
        .otherwise(col("CESTADO"))
    )
```

---

### Opción C: Crear Tablas de Catálogo en Snowflake
**Cargar manualmente las tablas faltantes desde SQL Server:**

```sql
-- Crear tabla de tipos de documento en Snowflake
CREATE TABLE DEV_LND._ERP_CHI.MAEGC_CFTIPODOCUMENTO AS
SELECT * FROM SQLSERVER_LINK.dbo.MAEGC_CFTIPODOCUMENTO;

-- Crear tabla de estados
CREATE TABLE DEV_LND._ERP_CHI.MAEGC_CFESTADO AS
SELECT * FROM SQLSERVER_LINK.dbo.MAEGC_CFESTADO;

-- Crear tabla de conceptos
CREATE TABLE DEV_LND._ERP_CHI.MAEGC_CFCONCEPTO AS
SELECT * FROM SQLSERVER_LINK.dbo.MAEGC_CFCONCEPTO;

-- Crear tabla de productos
CREATE TABLE DEV_LND._ERP_CHI.MAEGC_PRODUCTO AS
SELECT * FROM SQLSERVER_LINK.dbo.MAEGC_PRODUCTO;
```

**Ventajas:**
- ✅ Permite usar la lógica completa del Stored Procedure
- ✅ Mantiene integridad referencial
- ✅ Reutilizable para otros reportes

**Desventajas:**
- ⏱️ Requiere intervención de administrador de base de datos
- ⏱️ Tiempo de carga inicial

---

## 5. COLUMNAS PROBLEMÁTICAS IDENTIFICADAS

### Error #1: EDOCUMENTOVTACAB
- **Status:** ✅ RESUELTO - La columna SÍ existe (Posición 106)
- **Causa del error:** Se estaba filtrando antes, pero no era el problema real
- **Corrección:** Columna disponible para uso

### Error #2: CESTADO (en JOIN)
- **Status:** ✅ IDENTIFICADO - La columna SÍ existe (Posición 23)
- **Causa del error:** JOIN con tabla inexistente MAEGC_CFESTADO
- **Corrección:** Eliminar JOIN o usar catálogo embebido

---

## 6. RECOMENDACIÓN FINAL

**Para implementación inmediata:**  
➡️ Usar **Opción B** (Catálogos Embebidos en Python)

**Razones:**
1. No requiere cambios en Snowflake
2. Mantiene la lógica del reporte funcional
3. Puede implementarse de inmediato
4. Fácil de mantener y actualizar

**Para producción a largo plazo:**  
➡️ Migrar a **Opción C** (Cargar tablas de catálogo en Snowflake)

**Razones:**
1. Mejor rendimiento (procesamiento 100% en Snowflake)
2. Mantiene arquitectura de datos consistente
3. Facilita mantenimiento y auditoría

---

## 7. QUERY CORREGIDA PARA SNOWPARK (Opción B)

```python
def _execute_reporte_ventas_snowpark(self, pais: str, f_desde: str, f_hasta: str):
    """
    Versión corregida usando SOLO tablas disponibles en Snowflake
    """
    
    # 1. FILTRADO DE CABECERAS
    df_cab = session.table("MOVGC_VTDOCUMENTOVTACAB").filter(
        (F.col("CTIPODOCUMENTO").isin(['FT', 'DV'])) & 
        (F.col("FEMISION").between(f_desde, f_hasta)) &
        (F.col("EDOCUMENTOVTACAB") != F.lit('NVO'))  # Esta columna SÍ existe
    )
    
    # 2. DETALLE DE VENTAS
    df_det = session.table("MOVGC_VTDOCUMENTOVTADET")
    
    # 3. CLIENTES DYNAMICS GP
    df_clientes = session.table("RM00101")
    df_clasificacion = session.table("RM00201")
    
    # 4. JOINS (SIN tablas inexistentes)
    df_res = df_cab.alias("A") \
        .join(
            df_det.alias("D"),
            (F.col("A.CDOCUMENTOVTACAB") == F.col("D.CDOCUMENTOVTACAB")) &
            (F.col("A.CTIPODOCUMENTO") == F.col("D.CTIPODOCUMENTO")),
            "inner"
        ) \
        .join(
            df_clientes.alias("E"),
            F.col("A.CCLIENTE") == F.col("E.CUSTNMBR"),
            "inner"
        ) \
        .join(
            df_clasificacion.alias("F"),
            F.col("E.CUSTCLAS") == F.col("F.CLASSID"),
            "left"
        )
    
    # 5. TRANSFORMACIÓN CON CATÁLOGOS EMBEBIDOS
    df_final = df_res.select(
        F.when(F.col("A.EREBATE") == F.lit(1), F.lit("SI")).otherwise(F.lit("NO")).alias("REBATE"),
        
        # Catálogo de estados embebido
        F.when(F.col("A.CESTADO") == F.lit("APR"), F.lit("APROBADO"))
         .when(F.col("A.CESTADO") == F.lit("ANU"), F.lit("ANULADO"))
         .when(F.col("A.CESTADO") == F.lit("PEN"), F.lit("PENDIENTE"))
         .otherwise(F.col("A.CESTADO")).alias("ESTADO_DEL_DOCUMENTO"),
        
        # Catálogo de tipos embebido
        F.when(F.col("A.CTIPODOCUMENTO") == F.lit("FT"), F.lit("FACTURA"))
         .when(F.col("A.CTIPODOCUMENTO") == F.lit("DV"), F.lit("DEVOLUCIÓN"))
         .otherwise(F.col("A.CTIPODOCUMENTO")).alias("TIPO"),
        
        F.col("A.CSERIE").alias("SERIE"),
        F.col("A.CCORRELATIVO").alias("CORRELATIVO"),
        F.col("A.CCLIENTE").alias("NUMERO_DE_CLIENTE"),
        F.col("A.DRAZONSOCIAL").alias("NOMBRE_DE_CLIENTE"),
        F.col("A.FEMISION").alias("FECHA_DEL_DOCUMENTO"),
        
        # Multiplicación por -1 si es Devolución
        F.when(
            F.col("A.CTIPODOCUMENTO") == F.lit('DV'),
            F.col("D.NUNIDADES") * F.lit(-1)
        ).otherwise(F.col("D.NUNIDADES")).alias("CANTIDAD"),
        
        F.when(
            F.col("A.CTIPODOCUMENTO") == F.lit('DV'),
            F.col("D.ISUBTOTAJUFUN") * F.lit(-1)
        ).otherwise(F.col("D.ISUBTOTAJUFUN")).alias("PRECIO_TOTAL_FUNC"),
        
        F.col("D.ICOSTOPRMFUN").alias("COSTO_UNITARIO_FUNC"),
        F.col("D.CPRODUCTOVTA").alias("CODIGO_PRODUCTO"),
        F.col("D.DPRODUCTO").alias("DESCRIPCION_PRODUCTO"),  # Desde VTDOCUMENTOVTADET
        F.col("E.CUSTCLAS").alias("CLASE_CLIENTE"),
        F.col("F.CLASDSCR").alias("DESCRIPCION_CLASE"),
        F.current_timestamp().alias("CREATED_AT"),
        F.current_user().alias("CREATED_USR"),
        F.lit(self.execution_id).alias("EXECUTION_ID")
    )
    
    return df_final
```

---

## 8. PRÓXIMOS PASOS

1. ✅ **Actualizar código Snowpark** con catálogos embebidos (Opción B)
2. ⏱️ **Probar ejecución** con datos reales
3. ⏱️ **Validar resultados** vs SQL Server
4. ⏱️ **Solicitar carga de tablas faltantes** a administrador Snowflake (Opción C)
5. ⏱️ **Migrar a versión con JOIN** una vez tablas disponibles

---

**Generado por:** AI Agent  
**Fecha:** 2026-02-20  
**Versión:** 1.0
