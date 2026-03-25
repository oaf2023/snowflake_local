from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
import datetime
import os

def generar_manual():
    doc = Document()

    # --- PORTADA ---
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run('SNOWFLAKE DATA FACTORY v9.1.5')
    run.bold = True
    run.font.size = Pt(28)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run('\nMANUAL TÉCNICO DE ARQUITECTURA E INGESTA')
    run.font.size = Pt(18)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run('\n\nCONFIDENCIAL - GENOMMA LAB LATAM')
    run.bold = True
    run.font.size = Pt(14)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run('\n\n\nFecha: ' + datetime.datetime.now().strftime('%Y-%m-%d'))
    run.font.size = Pt(12)

    doc.add_page_break()

    # --- 2. INTRODUCCIÓN ---
    doc.add_heading('1. Introducción', level=1)
    doc.add_paragraph(
        'El Snowflake Data Factory es una plataforma de ETL híbrido diseñada para centralizar, '
        'transformar y disponibilizar datos provenientes de instancias regionales de SQL Server '
        '(Dynamics GP) hacia un entorno analítico moderno en Snowflake. '
        'La herramienta implementa una arquitectura de tres capas (LND -> STG -> CNS) para asegurar '
        'la trazabilidad, calidad y disponibilidad de la información de ventas y maestros en toda Latam.'
    )

    # --- 3. ARQUITECTURA ---
    doc.add_heading('2. Arquitectura de Software', level=1)
    doc.add_paragraph('La solución se basa en un stack tecnológico moderno y escalable:', style='List Bullet')
    doc.add_paragraph('Frontend: Streamlit, proporcionando una interfaz web interactiva para la gestión de ingestas y visualización de reportes.', style='List Bullet')
    doc.add_paragraph('Core Processing: Python 3.10+ utilizando el framework Snowpark para ejecución de lógica de negocio directamente en el motor de Snowflake, eliminando la latencia de transferencia de datos.', style='List Bullet')
    doc.add_paragraph('Motores de Datos: Origen en Microsoft SQL Server (instancias locales por país) y destino en Snowflake Cloud Data Platform.', style='List Bullet')

    # --- 4. ESTRUCTURA DE CARPETAS ---
    doc.add_heading('3. Estructura del Proyecto', level=1)
    table = doc.add_table(rows=1, cols=2)
    table.style = 'Table Grid'
    hdr_cells = table.rows[0].cells
    hdr_cells[0].text = 'Carpeta'
    hdr_cells[1].text = 'Descripción'

    folders = [
        ('ajuste/', 'Contiene el núcleo de la lógica (Agentes) y componentes de UI.'),
        ('config/', 'Archivos JSON de parametrización (países, las tablas, filtros temporales).'),
        ('mapeo/', 'Scripts y archivos CSV con metadatos técnicos de las tablas SQL Server.'),
        ('scripts/', 'Scripts SQL para la creación de objetos, automatización de tareas y streams en Snowflake.')
    ]

    for folder, desc in folders:
        row_cells = table.add_row().cells
        row_cells[0].text = folder
        row_cells[1].text = desc

    # --- 5. REGLAS DE NEGOCIO ---
    doc.add_heading('4. Reglas de Negocio Críticas', level=1)
    doc.add_heading('4.1. Normalización y Estándares', level=2)
    doc.add_paragraph(
        'Toda la ingesta se realiza bajo el estándar de codificación UTF-8. Para el manejo de campos '
        'numéricos decimales, se garantiza la compatibilidad con el estándar IEEE 754 para evitar '
        'errores de precisión de punto flotante en cálculos financieros.'
    )

    doc.add_heading('4.2. Reconstrucción de EAN (CAT_PRODUCTOS)', level=2)
    doc.add_paragraph(
        'La tabla CAT_PRODUCTOS se genera mediante la consolidación de MAEGC_PRODUCTO y MAEGC_PRODUCTOEQUIV. '
        'Se aplican joins específicos filtrados por código de país (cpais) para extraer correctamente los códigos '
        'de COMPRA, DUN, EAN y VENTA, asegurando que cada SKU tenga su identificador comercial actualizado.'
    )

    doc.add_heading('4.3. Cálculo de Facturación (Signos)', level=2)
    doc.add_paragraph(
        'En el procesamiento de ventas, se aplica una lógica de signos estricta: si el tipo de '
        'documento es \'DV\' (Devolución), las columnas NUNIDADES e ISUBTOTAJUFUN se multiplican por -1. '
        'Esto garantiza que los reportes de ventas netas reflejen correctamente el impacto de las devoluciones.'
    )

    # --- 6. CONFIGURACIÓN ---
    doc.add_heading('5. Configuración del Sistema', level=1)
    doc.add_paragraph(
        'El sistema es altamente parametrizable a través de archivos JSON en config/:', style='Body Text'
    )
    doc.add_paragraph('paises_config.json: Define servidores SQL, bases de datos y esquemas de Snowflake por país.', style='List Bullet')
    doc.add_paragraph('config_descarga.json: Controla la temporalidad de la ingesta (meses de histórico, filtros de fecha por tabla).', style='List Bullet')

    # --- 7. AGENTES ---
    doc.add_heading('6. Agentes del Ecosistema', level=1)
    agents = [
        ('ConnectionAgent', 'Gestiona el ciclo de vida de las conexiones a SQL Server y Snowflake, incluyendo reintentos y validación de drivers.'),
        ('ETLAgent', 'Orquesta la extracción de datos, aplicación de tipos de datos de Snowflake y ejecución de Snowpark para transformaciones en CNS.'),
        ('DQAgent', 'Encargado de la Validación de Calidad de Datos (Data Quality), verificando nulos, duplicados y consistencia de tipos.'),
        ('NovedadesAgent', 'Registra cada acción del sistema para auditoría interna y generación de registros de cambios.')
    ]
    for name, desc in agents:
        p = doc.add_paragraph(style='List Bullet')
        run = p.add_run(f'{name}: ')
        run.bold = True
        p.add_run(desc)

    # --- 8. DIAGRAMA DE FLUJO ---
    doc.add_heading('7. Diagrama de Flujo de Datos', level=1)
    doc.add_paragraph(
        '[SQL Server (País)]\n'
        '      |\n'
        '      v (ETLAgent: Extracción Incremental/Full)\n'
        '      |\n'
        ' [Snowflake: DEV_LND (Landing)]\n'
        '      |\n'
        '      v (ETLAgent: Normalización de Tipos)\n'
        '      |\n'
        ' [Snowflake: DEV_STG (Staging)]\n'
        '      |\n'
        '      v (Snowpark: Lógica de Negocio y Reportes)\n'
        '      |\n'
        ' [Snowflake: DEV_CNS (Consumo / Reporte de Ventas)]'
    )

    doc.save('Doc_tecnico.docx')
    print("Archivo 'Doc_tecnico.docx' generado con éxito.")

if __name__ == '__main__':
    generar_manual()
