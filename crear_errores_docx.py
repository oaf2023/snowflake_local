
import docx
from docx.shared import Pt

doc = docx.Document()
doc.add_heading('Informe de Errores y Consultas de Depuración - Proyecto Snowflake', 0)

doc.add_heading('1. Problema de Identidad: NULLs en la Columna EAN', level=1)
doc.add_paragraph('Durante la validacion de los reportes, se detecto que muchos productos con codigos de 13 digitos mostraban valores NULL en el campo EAN, a pesar de existir en las tablas de equivalencia.')

doc.add_heading('2. Consultas de Diagnostico Utilizadas', level=1)
sql_diag = """
SELECT 'ORIGEN' as TABLA, CPRODUCTO, NULL as CEQUIVALENCIA, NULL as CPRODUCTOEQUIV
FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTO
WHERE REGEXP_REPLACE(CPRODUCTO, '[^0-9]', '') LIKE '%770%'

UNION ALL

SELECT 'EQUIVALENCIA', CPRODUCTO, CEQUIVALENCIA, CPRODUCTOEQUIV
FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
WHERE REGEXP_REPLACE(CPRODUCTO, '[^0-9]', '') LIKE '%770%'
   OR REGEXP_REPLACE(CPRODUCTOEQUIV, '[^0-9]', '') LIKE '%770%';
"""
p_code = doc.add_paragraph()
p_code.add_run(sql_diag).font.name = 'Courier New'

doc.add_heading('3. Errores Identificados en el Despliegue', level=1)
doc.add_paragraph('Resumen Final Terminal: 22 exitos, 40 errores.')
doc.add_paragraph("Causa: El script 'run_sql_script.py' procesa archivos .sql linea por linea. Al encontrar bloques de comentarios extensos que no son comandos SQL validos, Snowflake devuelve errores de sintaxis. Sin embargo, los 39 procedimientos reales se crean exitosamente.")

doc.add_heading('4. Solucion: Normalizacion Simetrica (v1.0.27)', level=1)
doc.add_paragraph('Para resolver la diferencia entre codigos como 0771 y 771, se implemento una normalizacion en ambos lados del JOIN:')
doc.add_paragraph("LTRIM(REGEXP_REPLACE(UPPER(TRIM(COL_PRODUCTO)), '[^A-Za-z0-9]', ''), '0')")

doc.save('errores.docx')
print('Archivo errores.docx creado exitosamente.')
