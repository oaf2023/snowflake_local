
import os
import logging
from dotenv import load_dotenv
from ajuste.agents import ETLAgent, ConnectionAgent

# Configurar logging para ver progreso
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
load_dotenv()

target_tables = ["MOVGC_VTDOCUMENTOVTACAB", "MOVGC_VTDOCUMENTOVTADET"]
paises = ["COLOMBIA", "ECUADOR", "PERU"]

def ingest_missing_data():
    for pais in paises:
        print(f"\n>>>> PROCESANDO {pais} <<<<")
        conn, err = ConnectionAgent.connect_snowflake(pais)
        if err:
            print(f"  Error conectando a Snowflake {pais}: {err}")
            continue
            
        agent = ETLAgent(snowflake_conn=conn)
        
        for tabla in target_tables:
            print(f"  Analizando {tabla}...")
            result = agent.download_table(pais, tabla)
            if not result.success:
                print(f"    ERROR DESCARGA: {result.error}")
                continue
                
            print(f"    Descargadas {result.rows} filas. Cargando a Snowflake LND...")
            ok, msg = agent.execute_to_lnd(pais, tabla, result.dataframe)
            if ok:
                print(f"    OK: {tabla} cargada exitosamente.")
            else:
                print(f"    ERROR CARGA: {msg}")
                
        conn.close()

if __name__ == "__main__":
    ingest_missing_data()
