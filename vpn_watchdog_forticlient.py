"""
vpn_watchdog_forticlient.py
FortiClient VPN 7.4.3 - Windows - Watchdog + Reconexión automática
"""

import os, sys, time, socket, subprocess
from dataclasses import dataclass

# ── Configuración ──────────────────────────────────────────────
FORTISSL_EXE = os.getenv(
    "FORTISSL_EXE",
    r"C:\Program Files\Fortinet\FortiClient\FortiSSLVPNclient.exe"
)

VPN_NAME     = os.getenv("VPN_NAME",  "MI_VPN")         # nombre del perfil guardado
VPN_HOST     = os.getenv("VPN_HOST",  "10.201.10.3")    # gateway confirmado
VPN_PORT     = os.getenv("VPN_PORT",  "443")
VPN_USER     = os.getenv("VPN_USER",  "")               # setear como variable de entorno
VPN_PASS     = os.getenv("VPN_PASS",  "")               # NUNCA hardcodear

# Endpoint interno que solo responde si la VPN está activa
HC_HOST      = os.getenv("VPN_HC_HOST", "10.201.10.3")
HC_PORT      = int(os.getenv("VPN_HC_PORT", "443"))
HC_TIMEOUT   = float(os.getenv("VPN_HC_TIMEOUT", "3"))

CHECK_INTERVAL   = int(os.getenv("VPN_CHECK_INTERVAL", "10"))
FAIL_THRESHOLD   = int(os.getenv("VPN_FAIL_THRESHOLD", "3"))
RECONNECT_BACKOFF = int(os.getenv("VPN_RECONNECT_BACKOFF", "15"))

# ── Helpers ────────────────────────────────────────────────────
@dataclass
class Result:
    ok: bool
    detail: str

def _run(cmd: list, timeout: int = 90) -> tuple[int, str]:
    try:
        p = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=timeout, shell=False
        )
        out = (p.stdout or "").strip()[:800]
        return p.returncode, out
    except Exception as e:
        return 999, str(e)

def healthcheck(host: str, port: int, timeout: float) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False

# ── Reconexión FortiClient ─────────────────────────────────────
def disconnect() -> None:
    _run([FORTISSL_EXE, "disconnect"], timeout=30)

def reconnect_forticlient() -> Result:
    if not os.path.exists(FORTISSL_EXE):
        return Result(False, f"FortiSSLVPNclient.exe no encontrado en: {FORTISSL_EXE}")

    if not VPN_USER or not VPN_PASS:
        return Result(False, "VPN_USER o VPN_PASS no definidos como variables de entorno")

    disconnect()
    time.sleep(3)

    cmd = [
        FORTISSL_EXE, "connect",
        "-s", VPN_NAME,
        "-h", f"{VPN_HOST}:{VPN_PORT}",
        "-u", f"{VPN_USER}:{VPN_PASS}",
        "-i",   # ignorar cert inválido (si aplica)
        "-m",   # minimizar ventana
        "-q",   # quiet / sin interacción
    ]
    rc, out = _run(cmd, timeout=120)
    if rc == 0:
        return Result(True, out or "Conexión iniciada OK")
    return Result(False, f"rc={rc} | {out}")

# ── Loop principal ─────────────────────────────────────────────
def main() -> int:
    fails = 0
    print(f"[BOOT] Watchdog iniciado | gateway={VPN_HOST}:{VPN_PORT} | check cada {CHECK_INTERVAL}s")

    while True:
        ok = healthcheck(HC_HOST, HC_PORT, HC_TIMEOUT)

        if ok:
            msg = "[OK] Healthcheck recuperado." if fails > 0 else f"[OK] {HC_HOST}:{HC_PORT} accesible"
            print(msg)
            fails = 0
            time.sleep(CHECK_INTERVAL)
            continue

        fails += 1
        print(f"[WARN] Sin conectividad ({fails}/{FAIL_THRESHOLD})")

        if fails < FAIL_THRESHOLD:
            time.sleep(CHECK_INTERVAL)
            continue

        print("[INCIDENT] Ejecutando reconexión FortiClient...")
        r = reconnect_forticlient()
        print(f"{'[OK]' if r.ok else '[ERROR]'} {r.detail}")

        fails = 0
        time.sleep(RECONNECT_BACKOFF)

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\n[STOP] Watchdog detenido por usuario.")
        disconnect()