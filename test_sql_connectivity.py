
import os
from dotenv import load_dotenv
from ajuste.agents import ConnectionAgent, PAISES_CONFIG

load_dotenv()

def test_sql_all():
    paises = ["CHILE", "COLOMBIA", "ECUADOR", "PERU"]
    for pais in paises:
        print(f"\nProbando SQL Server {pais}...")
        res = ConnectionAgent.connect_mssql(pais)
        conn, driver, err = res
        if err:
            print(f"  ERROR: {err}")
        else:
            print(f"  OK: Conectado vía {driver}")
            conn.close()

if __name__ == "__main__":
    test_sql_all()
