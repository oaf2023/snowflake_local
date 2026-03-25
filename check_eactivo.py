# ============================================================================
# Archivo         : check_eactivo.py
# Descripción     : Verifica el tipo de dato y valores del campo EACTIVO en Snowflake
# Autor           : GitHub Copilot
# Fecha           : 2024-03-19
# Version         : 1.0.0
# Lenguaje        : Python 3.10
# Uso             : python check_eactivo.py
# ============================================================================

import os
import pandas as pd
from dotenv import load_dotenv
from ajuste.agents import ConnectionAgent

def main():
    load_dotenv()
    agent = ConnectionAgent()
    
    paises = ['CHILE', 'COLOMBIA', 'PERU', 'ECUADOR']
    # En Snowflake, la configuración de base de datos y esquema viene de paises_config.json
    # El ConnectionAgent ya resuelve esto basándose en el país.
    
    results = []

    for pais in paises:
        print(f"--- Consultando {pais} ---")
        ctx, err = agent.connect_snowflake(pais)
        
        if err or not ctx:
            print(f"Error conectando a {pais}: {err}")
            continue
            
        try:
            cur = ctx.cursor()
            
            # Busco la tabla MAEGC_PRODUCTO en cualquier esquema (LND o MDS habitualmente)
            # Primero intentamos listar tablas que coincidan
            cur.execute("SHOW TABLES LIKE 'MAEGC_PRODUCTO'")
            tables = cur.fetchall()
            
            if not tables:
                # Si no está en el esquema actual, buscamos en INFORMATION_SCHEMA
                cur.execute("SELECT TABLE_CATALOG, TABLE_SCHEMA, TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'MAEGC_PRODUCTO' LIMIT 1")
                tables = cur.fetchall()
            
            if not tables:
                print(f"No se encontró la tabla MAEGC_PRODUCTO para {pais}")
                continue
            
            # Dependiendo de si usamos SHOW o SELECT, los indices cambian
            # Si es SHOW TABLES: [1]=name, [3]=schema, [2]=db
            # Si es SELECT FROM INF_SCHEMA: [2]=name, [1]=schema, [0]=db
            
            if len(tables[0]) > 3: # Probablemente SHOW TABLES
                db_name = tables[0][2]
                schema = tables[0][3]
                table = tables[0][1]
            else: # Probablemente SELECT FROM INF_SCHEMA
                db_name = tables[0][0]
                schema = tables[0][1]
                table = tables[0][2]

            print(f"Tabla encontrada: {full_path}")
            
            # Intento ver TODAS las tablas en este esquema
            cur.execute(f"SHOW TABLES IN SCHEMA \"{db_name}\".\"{schema}\"")
            all_tables = [t[1] for t in cur.fetchall()]
            print(f"Tablas en el esquema: {all_tables}")

            # DESCRIBE
            try:
                cur.execute(f"DESCRIBE TABLE {full_path}")
                columns = cur.fetchall()
            except Exception as e:
                print(f"Falla DESCRIBE en {full_path}: {e}")
                # Si falla DESCRIBE, intentamos con SELECT LIMIT 1 para ver nombres de columnas
                cur.execute(f"SELECT * FROM {full_path} LIMIT 1")
                col_names = [desc[0].upper() for desc in cur.description]
                columns = [[name, "Unknown"] for name in col_names]

            col_names = [c[0].upper() for c in columns]
            print(f"Columnas en la tabla ({len(col_names)}): {col_names[:10]}...")

            eactivo_info = [c for c in columns if c[0].upper() == 'EACTIVO']
            
            dtype = "No Encontrado"
            distinct_values = []
            if eactivo_info:
                dtype = eactivo_info[1] if isinstance(eactivo_info[0], list) else eactivo_info[0][1]
                print(f"Tipo de dato: {dtype}")
                # SELECT DISTINCT
                cur.execute(f"SELECT DISTINCT EACTIVO FROM {full_path}")
                distinct_values = [str(v[0]) for v in cur.fetchall()]
                print(f"Valores únicos: {distinct_values}")
            else:
                print("Campo EACTIVO no encontrado")
            
            results.append({
                'Pais': pais,
                'Tabla': full_path,
                'Tipo': dtype,
                'Valores': distinct_values
            })
            
        except Exception as e:
            print(f"Error en {pais}: {e}")
        finally:
            ctx.close()

    print("\n--- RESUMEN FINAL ---")
    df = pd.DataFrame(results)
    print(df.to_string(index=False))

if __name__ == "__main__":
    main()
