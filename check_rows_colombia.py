
import os
from dotenv import load_dotenv
from ajuste.agents import ConnectionAgent

load_dotenv()

def check_size_colombia():
    print("Probando conexión a COLOMBIA...")
    res = ConnectionAgent.connect_mssql("COLOMBIA")
    conn, driver, err = res
    if err:
        print(f"  Error: {err}")
        return
        
    cur = conn.cursor()
    for tabla in ["MOVGC_VTDOCUMENTOVTACAB", "MOVGC_VTDOCUMENTOVTADET"]:
        cur.execute(f"SELECT COUNT(*) FROM {tabla}")
        count = cur.fetchone()[0]
        print(f"Filas en {tabla} (Colombia): {count:,}")
    cur.close()
    conn.close()

if __name__ == "__main__":
    check_size_colombia()
