
import os
from dotenv import load_dotenv
from ajuste.agents import ConnectionAgent

load_dotenv()

def check_sizes_others():
    for pais in ["ECUADOR", "PERU"]:
        print(f"\nProbando conexión a {pais}...")
        res = ConnectionAgent.connect_mssql(pais)
        conn, driver, err = res
        if err:
            print(f"  Error: {err}")
            continue
            
        cur = conn.cursor()
        for tabla in ["MOVGC_VTDOCUMENTOVTACAB", "MOVGC_VTDOCUMENTOVTADET"]:
            cur.execute(f"SELECT COUNT(*) FROM {tabla}")
            count = cur.fetchone()[0]
            print(f"  {tabla}: {count:,} filas")
        cur.close()
        conn.close()

if __name__ == "__main__":
    check_sizes_others()
