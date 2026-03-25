
import os
from dotenv import load_dotenv
from snowflake.connector import connect
from ajuste.helpers import resolve_snowflake_credentials
from ajuste.agents import PAISES_CONFIG

load_dotenv()

snowflake_params = {
    "account": os.getenv("SNOWFLAKE_ACCOUNT"),
    "user": os.getenv("SNOWFLAKE_USER"),
    "password": os.getenv("SNOWFLAKE_PASSWORD"),
    "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE", "GENOMMA"),
    "role": os.getenv("SNOWFLAKE_ROLE", "SYSADMIN"),
}

target_tables = ["MOVGC_VTDOCUMENTOVTACAB", "MOVGC_VTDOCUMENTOVTADET"]

def check_all_paises():
    paises = ["CHILE", "COLOMBIA", "ECUADOR", "PERU"]
    for pais in paises:
        print(f"\n--- PAIS: {pais} ---")
        config, err = resolve_snowflake_credentials(PAISES_CONFIG, snowflake_params, pais)
        if err:
            print(f"  Error resolviendo credenciales: {err}")
            continue
            
        try:
            conn = connect(**config)
            cur = conn.cursor()
            for tabla in target_tables:
                try:
                    cur.execute(f"SHOW TABLES LIKE '{tabla}' IN SCHEMA {config['database']}.{config['schema']}")
                    exists = len(cur.fetchall()) > 0
                    print(f"  - {tabla}: {'EXISTE' if exists else 'FALTA'} en {config['schema']}")
                except Exception as e:
                    print(f"  - {tabla}: ERROR ({e})")
            cur.close()
            conn.close()
        except Exception as e:
            print(f"  Error conectando a {pais}: {e}")

if __name__ == "__main__":
    check_all_paises()
