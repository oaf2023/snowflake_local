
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

def verify_colombia_lnd():
    config, err = resolve_snowflake_credentials(PAISES_CONFIG, snowflake_params, "COLOMBIA")
    if err:
        print(f"Error: {err}")
        return
        
    conn = connect(**config)
    cur = conn.cursor()
    try:
        cur.execute("SELECT CURRENT_DATABASE(), CURRENT_SCHEMA()")
        db, sc = cur.fetchone()
        print(f"Contexto: {db}.{sc}")
        
        cur.execute("SHOW TABLES")
        tables = [r[1] for r in cur.fetchall()]
        print(f"Tablas encontradas: {tables}")
        
        if "MOVGC_VTDOCUMENTOVTACAB" in tables:
            cur.execute("SELECT COUNT(*) FROM MOVGC_VTDOCUMENTOVTACAB")
            count = cur.fetchone()[0]
            print(f"Filas cargadas en Snowflake (COLOMBIA LND): {count:,}")
        else:
            print("ERROR: MOVGC_VTDOCUMENTOVTACAB no está en la lista de tablas.")
    except Exception as exc:
        print(f"Error consultando tabla: {exc}")
    finally:
        cur.close()
        conn.close()

if __name__ == "__main__":
    verify_colombia_lnd()
