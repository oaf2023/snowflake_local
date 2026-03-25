# ============================================================================
# Archivo         : investigacion/generar_conclusion_docx.py
# Descripción     : Genera el documento de conclusión primaria en formato DOCX.
# Autor           : GitHub Copilot
# Fecha           : 2026-03-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python investigacion/generar_conclusion_docx.py
# ============================================================================

from __future__ import annotations
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from datetime import datetime
from pathlib import Path

def generar_conclusion():
    doc = Document()
    
    # Título Principal
    title = doc.add_heading('CONCLUSIÓN PRIMARIA: DIAGNÓSTICO DE INTEGRIDAD DE DATOS', 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Metadatos
    p = doc.add_paragraph()
    p.add_run(f"Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n").bold = True
    p.add_run("Autor: GitHub Copilot / Sistema de Auditoría Snowflake\n").bold = True
    p.add_run("Proyecto: Integración de Datos Multi-País (Atlas Productos)").bold = True

    # Sección 1: Contexto
    doc.add_heading('1. Contexto del Análisis', level=1)
    doc.add_paragraph(
        'Tras la ejecución de procesos de limpieza masiva mediante REGEXP_REPLACE y auditorías multi-tabla en los esquemas '
        'LND, STG y CNS para los países analizados (Chile, Colombia, Ecuador y Perú), se presentan los hallazgos definitivos.'
    )

    # Sección 2: Hallazgos en CHILE
    doc.add_heading('2. Hallazgos en CHILE (Caso de Estudio)', level=1)
    doc.add_paragraph(
        'El reporte de integridad multi-tabla revela discrepancias significativas que afectan directamente a la calidad del catálogo final:'
    )
    
    items = [
        '723 Productos Activos con "EAN MISSING": Registros que existen en la tabla maestra (MAEGC_PRODUCTO) pero que '
        'carecen de una equivalencia válida (EAN12, EAN13, EAN14, o GLOBAL) en la tabla MAEGC_PRODUCTOEQUIV.',
        
        'Discrepancia de Integridad en Líneas (9 registros): Fallo en el JOIN debido a códigos de línea asignados a productos '
        'que no están registrados en la tabla maestra de jerarquía de líneas (MAEGC_LINEA).',
        
        'Validación de Limpieza: Se confirma mediante los procesos de normalización que la pérdida de datos NO se debe a ruido '
        '(ceros a la izquierda, espacios o caracteres especiales), sino a la ausencia física del dato en la fuente.'
    ]
    
    for item in items:
        doc.add_paragraph(item, style='List Bullet')

    # Sección 3: Diagnóstico Técnico
    doc.add_heading('3. Diagnóstico Técnico', level=1)
    doc.add_paragraph(
        'La problemática detectada no reside en la infraestructura de Snowflake ni en los scripts de transformación (ETL). '
        'Se trata de un problema de INTEGRIDAD REFERENCIAL EN LA FUENTE (Microsoft Dynamics GP / SQL Server). El motor de '
        'datos está operando correctamente, identificando con precisión los "registros huérfanos" de información prioritaria.'
    )

    # Sección 4: Recomendación
    doc.add_heading('4. Recomendación Estratégica', level=1)
    doc.add_paragraph(
        'Se recomienda la intervención inmediata de la unidad de Data Stewardship (Maestros) para realizar un proceso de '
        'REGULARIZACIÓN MASIVA de los 723 EANs faltantes en el sistema origen SQL Server. Esto asegurará que el catálogo de '
        'productos sea confiable para la red de distribución.'
    )

    # Guardar
    output_path = Path("conclusion_primaria.docx")
    doc.save(output_path)
    print(f"Documento generado exitosamente en: {output_path.absolute()}")

if __name__ == "__main__":
    generar_conclusion()
