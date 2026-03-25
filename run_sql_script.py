# ============================================================================
# Archivo         : run_sql_script.py
# Descripción  : Utilidad para ejecutar scripts de Snowflake con delimitadores $$
# Autor             : GitHub Copilot
# Fecha             : "2024-02-27"
# Version          : 1.2.3
# Lenguaje       : Python 3.10
# Uso                : python run_sql_script.py
# ============================================================================

import os
import re
from dotenv import load_dotenv
from ajuste.agents import ConnectionAgent

def split_snowflake_sql(sql_content):
    """
    Divide el contenido SQL en comandos individuales, respetando los bloques $$
    de los Stored Procedures de Snowflake.
    """
    statements = []
    current_statement = []
    in_dollar_block = False
    
    lines = sql_content.split('\n')
    
    for line in lines:
        dollar_count = line.count('$$')
        
        if dollar_count % 2 != 0:
            in_dollar_block = not in_dollar_block
            
        current_statement.append(line)
        
        normalized_line = line.strip()
        if not in_dollar_block and normalized_line.endswith(';'):
            statements.append('\n'.join(current_statement))
            current_statement = []
            
    if current_statement:
        stmt = '\n'.join(current_statement).strip()
        if stmt:
            statements.append(stmt)
            
    return statements

def run():
    load_dotenv()
    sql_path = r'C:\Ciencia de Datos\SnowFlake_local\scripts\snowflake_reportes_stored_procedures.sql'
    
    if not os.path.exists(sql_path):
        print(f"Error: No se encuentra el archivo en {sql_path}")
        return

    print(f"--- Cargando script: {sql_path} ---")
    with open(sql_path, 'r', encoding='utf-8') as f:
        content = f.read()

    commands = split_snowflake_sql(content)
    print(f"Se detectaron {len(commands)} comandos potenciales.")

    agent = ConnectionAgent()
    try:
        # Retorna Tuple[Any, Optional[str]] -> (conn, error_msg)
        ctx, err = agent.connect_snowflake('CHILE')
    except Exception as e:
        print(f"Error al llamar a connect_snowflake: {e}")
        return
    
    if err:
        print(f"Error de conexión: {err}")
        return
    
    if not ctx:
        print("Error: No se obtuvo el objeto de conexión.")
        return

    try:
        cur = ctx.cursor()
        total = len(commands)
        success_count = 0
        error_count = 0

        for i, cmd in enumerate(commands, 1):
            cmd_clean = cmd.strip()
            if not cmd_clean or (cmd_clean.startswith('--') and ';' not in cmd_clean):
                continue
                
            preview = cmd_clean[:60].replace('\n', ' ').strip()
            print(f"[{i}/{total}] Ejecutando: {preview}...")
            
            try:
                cur.execute(cmd_clean)
                print(" -> OK")
                success_count += 1
            except Exception as e:
                print(f" -> ERROR en comando {i}: {str(e)[:200]}")
                error_count += 1
                
        print(f"\n--- Resumen Final: {success_count} exitos, {error_count} errores ---")
    finally:
        try:
            ctx.close()
            print("Conexión cerrada.")
        except:
            pass

if __name__ == "__main__":
    run()
