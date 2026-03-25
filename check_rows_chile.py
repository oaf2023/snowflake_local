
import os
from dotenv import load_dotenv
from snowflake.connector import connect
from ajuste.helpers import PAISES_CONFIG, resolve_snowflake_credentials

load_dotenv()

snowflake_params = {
    "account": os.getenv("SNOWFLAKE_ACCOUNT"),
    "user": os.getenv("SNOWFLAKE_USER"),
    "password": os.getenv("SNOWFLAKE_PASSWORD"),
    "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE", "GENOMMA"),
    "role": os.getenv("SNOWFLAKE_ROLE", "SYSADMIN"),
}

def check_size_chile():
    config, err = resolve_snowflake_credentials(PAISES_CONFIG, snowflake_params, "CHILE")
    if err:
        print(f"Error: {err}")
        return
        
    conn = connect(**config)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM MOVGC_VTDOCUMENTOVTACAB")
    count = cur.fetchone()[0]
    print(f"Filas en MOVGC_VTDOCUMENTOVTACAB (Chile): {count}")
    cur.close()
    conn.close()

if __name__ == "__main__":
    check_size_chile()
