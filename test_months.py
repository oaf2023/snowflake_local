import json
import sys

def main():
    with open('config/config_descarga.json', 'r', encoding='utf-8') as f:
        config_descargas = json.load(f)

    temporal = config_descargas.get("configuracion_temporal", {})
    es_inicial = bool(temporal.get("es_carga_inicial", False))
    key = "carga_inicial_meses" if es_inicial else "carga_incremental_meses"
    val = temporal.get(key, 6)
    months = int(val)
    months_back = months if months > 0 else 6

    print(f"es_inicial: {es_inicial}")
    print(f"key: {key}")
    print(f"val: {val}")
    print(f"months_back: {months_back}")

if __name__ == "__main__":
    main()
