
import os
import snowflake.connector
import json
from dotenv import load_dotenv

def debug_ean_data(pais='CHILE'):
    load_dotenv()
    with open('config/paises_config.json', 'r') as f:
        config = json.load(f)
    
    sf_cfg = config[pais]['snowflake']
    db_cns = sf_cfg['database_cns']
    sch_cns = sf_cfg['schema_cns']
    
    # Código de país según mapeo en agents.py
    _PAIS_CODE = {"CHILE": "CL", "PERU": "PE", "COLOMBIA": "CO", "ECUADOR": "EC"}
    cpais = _PAIS_CODE.get(pais.upper(), "CL")
    
    print(f"--- Debug EAN para {pais} (CPAIS='{cpais}') ---")
    
    try:
        conn = snowflake.connector.connect(
            user=os.getenv('SNOWFLAKE_USER'),
            password=os.getenv('SNOWFLAKE_PASSWORD'),
            account=os.getenv('SNOWFLAKE_ACCOUNT'),
            warehouse=os.getenv('SNOWFLAKE_WAREHOUSE'),
            role=os.getenv('SNOWFLAKE_ROLE')
        )
        cur = conn.cursor()
        
        # 1. Ver qué tipos de equivalencia existen para este país
        print(f"\nTipos de equivalencia en MAEGC_PRODUCTOEQUIV para CPAIS='{cpais}':")
        query1 = f"""
            SELECT TRIM(CEQUIVALENCIA) as TIPO, COUNT(*) as TOTAL 
            FROM {db_cns}.{sch_cns}.MAEGC_PRODUCTOEQUIV 
            WHERE TRIM(CPAIS) = '{cpais}'
            GROUP BY 1
        """
        cur.execute(query1)
        res1 = cur.fetchall()
        for r in res1:
            print(f" - {r[0]}: {r[1]} filas")
        
        # 2. Ver una muestra de datos de MAEGC_PRODUCTOEQUIV para buscar un posible EAN
        print(f"\nMuestra de datos en MAEGC_PRODUCTOEQUIV (CPAIS='{cpais}'):")
        query2 = f"""
            SELECT CPRODUCTO, CEQUIVALENCIA, CPRODUCTOEQUIV 
            FROM {db_cns}.{sch_cns}.MAEGC_PRODUCTOEQUIV 
            WHERE TRIM(CPAIS) = '{cpais}'
            LIMIT 5
        """
        cur.execute(query2)
        res2 = cur.fetchall()
        for r in res2:
            print(f" - Prod: {r[0]} | Tipo: {r[1]} | Valor: {r[2]}")
            
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    debug_ean_data('CHILE')
