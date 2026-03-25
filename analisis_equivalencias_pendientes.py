
import os
import snowflake.connector
import json
from dotenv import load_dotenv
import pandas as pd

def list_unprocessed_equivalences(pais='CHILE'):
    load_dotenv()
    with open('config/paises_config.json', 'r') as f:
        config = json.load(f)
    
    sf_cfg = config[pais]['snowflake']
    db_cns = sf_cfg['database_cns']
    sch_cns = sf_cfg['schema_cns']
    
    _PAIS_CODE = {"CHILE": "CL", "PERU": "PE", "COLOMBIA": "CO", "ECUADOR": "EC"}
    cpais = _PAIS_CODE.get(pais.upper(), "CL")
    
    # Lista de los que YA estamos procesando (para excluirlos)
    processed_types = ('EAN12', 'EAN14', 'GLOBAL')
    
    print(f"--- Listado de Equivalencias NO procesadas como EAN para {pais} ---")
    
    try:
        conn = snowflake.connector.connect(
            user=os.getenv('SNOWFLAKE_USER'),
            password=os.getenv('SNOWFLAKE_PASSWORD'),
            account=os.getenv('SNOWFLAKE_ACCOUNT'),
            warehouse=os.getenv('SNOWFLAKE_WAREHOUSE'),
            role=os.getenv('SNOWFLAKE_ROLE')
        )
        cur = conn.cursor()
        
        # 1. Obtener conteo por tipo de equivalencia (excluyendo lo ya procesado)
        query = f"""
            SELECT 
                TRIM(CEQUIVALENCIA) as TIPO_EQUIVALENCIA, 
                COUNT(*) as TOTAL_REGISTROS,
                ANY_VALUE(CPRODUCTOEQUIV) as EJEMPLO_VALOR
            FROM {db_cns}.{sch_cns}.MAEGC_PRODUCTOEQUIV 
            WHERE TRIM(CPAIS) = '{cpais}'
            AND TRIM(CEQUIVALENCIA) NOT IN {processed_types}
            GROUP BY 1
            ORDER BY 2 DESC
        """
        cur.execute(query)
        df_unprocessed = cur.fetch_pandas_all()
        
        if not df_unprocessed.empty:
            print("\nResumen de tipos de códigos encontrados (que NO son EAN12/EAN14/GLOBAL):")
            print(df_unprocessed.to_string(index=False))
            
            # Guardar a un archivo para que el usuario pueda revisarlo detenidamente
            output_file = f"reporte_equivalencias_pendientes_{pais}.csv"
            df_unprocessed.to_csv(output_file, index=False)
            print(f"\n✅ Se ha generado el archivo '{output_file}' con el detalle completo.")
        else:
            print("\nNo se encontraron tipos de equivalencia adicionales para este país.")

        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    list_unprocessed_equivalences('CHILE')
