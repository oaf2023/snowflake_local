
import os
import snowflake.connector
import json
from dotenv import load_dotenv

def investigate_discrepancy(pais='CHILE'):
    load_dotenv()
    with open('config/paises_config.json', 'r') as f:
        config = json.load(f)
    
    sf_cfg = config[pais]['snowflake']
    db_cns = sf_cfg['database_cns']
    sch_cns = sf_cfg['schema_cns']
    
    _PAIS_CODE = {"CHILE": "CL", "PERU": "PE", "COLOMBIA": "CO", "ECUADOR": "EC"}
    cpais = _PAIS_CODE.get(pais.upper(), "CL")
    
    print(f"--- Investigación de Discrepancia en EAN para {pais} ---")
    
    try:
        conn = snowflake.connector.connect(
            user=os.getenv('SNOWFLAKE_USER'),
            password=os.getenv('SNOWFLAKE_PASSWORD'),
            account=os.getenv('SNOWFLAKE_ACCOUNT'),
            warehouse=os.getenv('SNOWFLAKE_WAREHOUSE'),
            role=os.getenv('SNOWFLAKE_ROLE')
        )
        cur = conn.cursor()
        
        # 1. Total en MAEGC_PRODUCTO
        cur.execute(f"SELECT COUNT(*) FROM {db_cns}.{sch_cns}.MAEGC_PRODUCTO")
        total_mae = cur.fetchone()[0]
        
        # 2. Total Activos en MAEGC_PRODUCTO
        cur.execute(f"SELECT COUNT(*) FROM {db_cns}.{sch_cns}.MAEGC_PRODUCTO WHERE COALESCE(EACTIVO, 0) = 1")
        total_activos = cur.fetchone()[0]
        
        # 3. Productos que tienen AL MENOS UN EAN (EAN12, EAN14, GLOBAL) en MAEGC_PRODUCTOEQUIV para este país
        cur.execute(f"""
            SELECT COUNT(DISTINCT CPRODUCTO) 
            FROM {db_cns}.{sch_cns}.MAEGC_PRODUCTOEQUIV 
            WHERE TRIM(CPAIS) = '{cpais}' 
            AND TRIM(CEQUIVALENCIA) IN ('EAN12', 'EAN14', 'GLOBAL')
        """)
        productos_con_ean_equivalencia = cur.fetchone()[0]

        # 4. Total en la tabla resultante CAT_PRODUCTOS
        cur.execute(f"SELECT COUNT(*) FROM {db_cns}.{sch_cns}.CAT_PRODUCTOS")
        total_cat = cur.fetchone()[0]
        
        # 5. Total con EAN no vacío en CAT_PRODUCTOS
        cur.execute(f"SELECT COUNT(*) FROM {db_cns}.{sch_cns}.CAT_PRODUCTOS WHERE EAN IS NOT NULL AND EAN <> ''")
        total_cat_ean = cur.fetchone()[0]

        print(f"1. Total registros en MAEGC_PRODUCTO: {total_mae}")
        print(f"2. Productos activos (EACTIVO=1): {total_activos} (Esto explica por qué CAT_PRODUCTOS tiene {total_cat} registros)")
        print(f"3. Productos con equivalencias EAN detectadas en fuente: {productos_con_ean_equivalencia}")
        print(f"4. Registros en CAT_PRODUCTOS con EAN poblado: {total_cat_ean}")
        
        if total_activos > total_cat_ean:
            print(f"\nANÁLISIS: Hay {total_activos - total_cat_ean} productos ACTIVOS que NO tienen un código EAN asignado en la tabla de equivalencias para el país '{cpais}'.")

        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    investigate_discrepancy('CHILE')
