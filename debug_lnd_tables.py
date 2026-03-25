
import logging
from ajuste.agents import ETLAgent, ConnectionAgent
from dotenv import load_dotenv

# Configurar logging para ver qué pasa
logging.basicConfig(level=logging.INFO)
load_dotenv()

def debug_lnd():
    # Obtener conexión usando el método estático correcto
    conn, err = ConnectionAgent.connect_snowflake("CHILE")
    if err:
        print(f"Error conectando a Snowflake: {err}")
        return
        
    agent = ETLAgent(snowflake_conn=conn)
    
    print("\nVerificando tablas LND para CHILE...")
    estado = agent.verificar_tablas_en_lnd("CHILE")
    
    target_tables = ["MOVGC_VTDOCUMENTOVTACAB", "MOVGC_VTDOCUMENTOVTADET"]
    for t in target_tables:
        exists = estado.get(t, False)
        print(f"  - {t}: {'EXISTE' if exists else 'FALTA'}")
    
    agent.snowflake_conn.close()

if __name__ == "__main__":
    debug_lnd()
