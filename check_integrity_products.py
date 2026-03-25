
import os
import snowflake.connector
import json
from dotenv import load_dotenv

def check_referential_integrity(pais='CHILE'):
    load_dotenv()
    with open('config/paises_config.json', 'r') as f:
        config = json.load(f)
    
    sf_cfg = config[pais]['snowflake']
    db_cns = sf_cfg['database_cns']
    sch_cns = sf_cfg['schema_cns']
    
    _PAIS_CODE = {"CHILE": "CL", "PERU": "PE", "COLOMBIA": "CO", "ECUADOR": "EC"}
    cpais = _PAIS_CODE.get(pais.upper(), "CL")
    
    print(f"--- Verificación de Integridad Referencial para {pais} (CPAIS='{cpais}') ---")
    
    try:
        conn = snowflake.connector.connect(
            user=os.getenv('SNOWFLAKE_USER'),
            password=os.getenv('SNOWFLAKE_PASSWORD'),
            account=os.getenv('SNOWFLAKE_ACCOUNT'),
            warehouse=os.getenv('SNOWFLAKE_WAREHOUSE'),
            role=os.getenv('SNOWFLAKE_ROLE')
        )
        cur = conn.cursor()
        
        # 1. Total de equivalencias para este país
        cur.execute(f"SELECT COUNT(*) FROM {db_cns}.{sch_cns}.MAEGC_PRODUCTOEQUIV WHERE TRIM(CPAIS) = '{cpais}'")
        total_equiv = cur.fetchone()[0]
        
        # 2. Equivalencias huérfanas (que NO existen en MAEGC_PRODUCTO)
        cur.execute(f"""
            SELECT COUNT(*) 
            FROM {db_cns}.{sch_cns}.MAEGC_PRODUCTOEQUIV E
            LEFT JOIN {db_cns}.{sch_cns}.MAEGC_PRODUCTO P ON TRIM(E.CPRODUCTO) = TRIM(P.CPRODUCTO)
            WHERE TRIM(E.CPAIS) = '{cpais}'
            AND P.CPRODUCTO IS NULL
        """)
        huerfanas = cur.fetchone()[0]
        
        # 3. Muestra de huérfanas si existen
        if huerfanas > 0:
            print(f"ATENCIÓN: Se encontraron {huerfanas} equivalencias huérfanas para {pais}.")
            cur.execute(f"""
                SELECT DISTINCT TRIM(E.CPRODUCTO) as CODIGO_HUERFANO
                FROM {db_cns}.{sch_cns}.MAEGC_PRODUCTOEQUIV E
                LEFT JOIN {db_cns}.{sch_cns}.MAEGC_PRODUCTO P ON TRIM(E.CPRODUCTO) = TRIM(P.CPRODUCTO)
                WHERE TRIM(E.CPAIS) = '{cpais}'
                AND P.CPRODUCTO IS NULL
                LIMIT 5
            """)
            codigos = cur.fetchall()
            print("Ejemplos de códigos en equivalencias que NO están en la maestra:")
            for c in codigos:
                print(f" - {c[0]}")
        else:
            print(f"RESULTADO: Integridad perfecta. Las {total_equiv} equivalencias de {pais} tienen su producto correspondiente en MAEGC_PRODUCTO.")

        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_referential_integrity('CHILE')
