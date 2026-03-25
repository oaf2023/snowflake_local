import os
import pandas as pd
from dotenv import load_dotenv
from ajuste.agents import ETLAgent, PAISES_CONFIG
from ajuste.helpers import resolve_snowflake_credentials, get_env
import snowflake.connector

# Cargar variables de entorno
load_dotenv()

def test_ingesta_robusta():
    print("--- INICIANDO TEST DE INGESTA ROBUSTA ---")
    
    # 1. Preparar configuraciones
    snowflake_config = {
        "account":   get_env("SNOWFLAKE_ACCOUNT"),
        "user":      get_env("SNOWFLAKE_USER"),
        "password":  get_env("SNOWFLAKE_PASSWORD"),
        "warehouse": get_env("SNOWFLAKE_WAREHOUSE", "GENOMMA"),
        "role":      get_env("SNOWFLAKE_ROLE"),
    }
    
    # Pruebas para Chile (NOT NULL) y Ecuador (Casing)
    pruebas = [
        {"pais": "CHILE", "table": "GL00100", "column": "ACTINDX"},
        {"pais": "ECUADOR", "table": "MAEGC_CFCONCEPTO", "column": "cConcepto"} # Nota: cConcepto en minúscula en metadatos
    ]

    for p_cfg in pruebas:
        pais = p_cfg["pais"]
        table = p_cfg["table"]
        print(f"\n>>> PROBANDO PAIS: {pais} | TABLA: {table}")
        
        try:
            creds, err = resolve_snowflake_credentials(PAISES_CONFIG, snowflake_config, pais)
            if err:
                print(f"ERROR credentials: {err}")
                continue
                
            conn = snowflake.connector.connect(**creds)
            print(f"OK: Conexion a Snowflake exitosa ({pais}).")
        except Exception as e:
            print(f"ERROR de conexion ({pais}): {e}")
            continue

        agent = ETLAgent(snowflake_conn=conn)
        
        # Mock Data
        # Para MAEGC_CFCONCEPTO, el metadatos dice cConcepto (int, NOT NULL)
        data = {
            p_cfg["column"]: [1, None, ""], 
            "TEST_COL": ["A", "B", "C"]
        }
        df = pd.DataFrame(data)
        
        try:
            print(f"Ejecutando ingesta a LND...")
            ok, msg = agent.execute_to_lnd(pais, table, df)
            
            if ok:
                print(f"OK: INGESTA EXITOSA: {msg}")
            else:
                print(f"ERROR: INGESTA FALLIDA: {msg}")
                
        except Exception as e:
            print(f"ERROR: EXCEPCION DURANTE EL TEST: {e}")
        finally:
            conn.close()

if __name__ == "__main__":
    test_ingesta_robusta()

