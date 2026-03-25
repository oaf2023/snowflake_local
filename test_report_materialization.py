
import os
import snowflake.connector
import json
import pandas as pd
from dotenv import load_dotenv

# Cargar configuraciones
def load_test_config():
    with open('config/paises_config.json', 'r') as f:
        return json.load(f)

def run_report_test(pais='CHILE'):
    load_dotenv()
    config = load_test_config()
    
    sf_cfg = config[pais]['snowflake']
    db_cns = sf_cfg['database_cns']
    sch_cns = sf_cfg['schema_cns']
    
    print(f"\n--- Probando Reportes para {pais} ---")
    print(f"Target: {db_cns}.{sch_cns}")
    
    try:
        conn = snowflake.connector.connect(
            user=os.getenv('SNOWFLAKE_USER'),
            password=os.getenv('SNOWFLAKE_PASSWORD'),
            account=os.getenv('SNOWFLAKE_ACCOUNT'),
            warehouse=os.getenv('SNOWFLAKE_WAREHOUSE'),
            role=os.getenv('SNOWFLAKE_ROLE')
        )
        cur = conn.cursor()
        
        # 1. Verificar si la tabla FACTURACION existe en el nuevo esquema
        print(f"Verificando {db_cns}.{sch_cns}.FACTURACION...")
        cur.execute(f"SELECT COUNT(*) FROM {db_cns}.{sch_cns}.FACTURACION LIMIT 10")
        row = cur.fetchone()
        print(f"Resultado FACTURACION: {row[0]} filas encontradas.")
        
        # 2. Verificar CAT_PRODUCTOS
        print(f"Verificando {db_cns}.{sch_cns}.CAT_PRODUCTOS...")
        cur.execute(f"SELECT COUNT(*) FROM {db_cns}.{sch_cns}.CAT_PRODUCTOS LIMIT 10")
        row = cur.fetchone()
        print(f"Resultado CAT_PRODUCTOS: {row[0]} filas encontradas.")
        
        cur.close()
        conn.close()
        print("--- Prueba finalizada con éxito ---")
        
    except Exception as e:
        print(f"ERROR en la prueba: {str(e)}")

if __name__ == "__main__":
    run_report_test('CHILE')
