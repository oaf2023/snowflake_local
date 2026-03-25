# ============================================================================
# Archivo         : check_eactivo_v2.py
# Descripción     : Verifica tipo de dato y valores de EACTIVO de forma robusta
# Autor           : GitHub Copilot
# Fecha           : 2024-03-19
# Version         : 2.0.0
# Lenguaje        : Python 3.10
# Uso             : python check_eactivo_v2.py
# ============================================================================

import os
import pandas as pd
from dotenv import load_dotenv
from ajuste.agents import ConnectionAgent

def main():
    load_dotenv()
    agent = ConnectionAgent()
    paises = ['CHILE', 'COLOMBIA', 'PERU', 'ECUADOR']
    results = []

    for pais in paises:
        print(f"\n--- EXPLORANDO {pais} ---")
        ctx, err = agent.connect_snowflake(pais)
        if err or not ctx:
            print(f"Error conectando a {pais}: {err}")
            continue
            
        try:
            cur = ctx.cursor()
            
            # Busco esquemas disponibles para orientarme
            cur.execute("SELECT CURRENT_DATABASE(), CURRENT_SCHEMA()")
            db, sc = cur.fetchone()
            print(f"Contexto actual: DB={db}, SCHEMA={sc}")

            # Busco tablas que contengan 'PRODUCTO'
            cur.execute("SHOW TABLES LIKE '%PRODUCTO%'")
            tables = cur.fetchall()
            if not tables:
                print("No se encontraron tablas con 'PRODUCTO' en el esquema actual.")
                # Intento buscar en INFORMATION_SCHEMA.TABLES por si acaso
                cur.execute("SELECT TABLE_SCHEMA, TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME LIKE '%PRODUCTO%'")
                tables_info = cur.fetchall()
                for s, n in tables_info:
                    print(f"Sugerencia: {s}.{n}")
            
            # Filtro por MAEGC_PRODUCTO
            target = [t for t in tables if t[1].upper() == 'MAEGC_PRODUCTO']
            if not target:
                print("MAEGC_PRODUCTO no encontrada con SHOW TABLES en este esquema.")
                continue
            
            # target[0][1] = Name, target[0][3] = Schema, target[0][2] = DB
            f_db, f_sc, f_name = target[0][2], target[0][3], target[0][1]
            full_path = f'"{f_db}"."{f_sc}"."{f_name}"'
            print(f"Tabla confirmada: {full_path}")

            # DESCRIBE
            cur.execute(f"DESCRIBE TABLE {full_path}")
            cols = cur.fetchall()
            eactivo_col = [c for c in cols if c[0].upper() == 'EACTIVO']
            
            if eactivo_col:
                dtype = eactivo_col[0][1]
                print(f"EACTIVO encontrado. Tipo: {dtype}")
                
                cur.execute(f"SELECT DISTINCT EACTIVO FROM {full_path}")
                vals = [str(v[0]) for v in cur.fetchall()]
                print(f"Valores distintos: {vals}")
                
                results.append({
                    'Pais': pais,
                    'Tipo': dtype,
                    'Valores': vals
                })
            else:
                print("EACTIVO no está en esta tabla.")
                all_cols = [c[0] for c in cols]
                print(f"Columnas disponibles: {all_cols[:10]}...")

        except Exception as e:
            print(f"Error procesando {pais}: {e}")
        finally:
            ctx.close()

    if results:
        print("\n=== RESUMEN DE EACTIVO ===")
        print(pd.DataFrame(results).to_string(index=False))
    else:
        print("\nNo se pudo obtener información de EACTIVO en ningún país.")

if __name__ == "__main__":
    main()
