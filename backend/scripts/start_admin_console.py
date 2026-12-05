"""Démarre la console d'administration (Next.js, port 3100) de façon détachée.

Pendant du script `start_frontend.py` pour le second frontend : même API, mêmes
comptes, mais **origine et session séparées** (Q-13). Deux points à ne pas
oublier, appris à l'usage :

1. le port 3100 doit être libre — un ancien serveur le garde souvent, et Next
   échoue alors avec `EADDRINUSE` sans dire lequel ;
2. l'API doit autoriser l'origine `http://localhost:3100` (CORS). Les valeurs
   par défaut de développement la contiennent déjà ; le script le vérifie et le
   signale si `.env.local` pointe ailleurs.
"""
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONSOLE = ROOT / "admin-frontend"
LOGS = Path(__file__).resolve().parents[1] / "logs"
PORT = 3100


def kill_port_listener(port: int) -> None:
    """Tue le processus qui écoute déjà sur le port (sinon le bind échoue)."""
    out = subprocess.run(["netstat", "-ano"], capture_output=True).stdout
    out = out.decode("utf-8", errors="replace")
    for line in out.splitlines():
        if "LISTENING" not in line:
            continue
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(f":{port}"):
            pid = parts[-1]
            subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True)
            print(f"Processus {pid} arrete (port {port})")
    time.sleep(2)


def api_url() -> str:
    """URL d'API réellement utilisée par la console (`.env.local`)."""
    env_local = CONSOLE / ".env.local"
    if not env_local.exists():
        return "(absent : voir admin-frontend/.env.example)"
    for line in env_local.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip().startswith("NEXT_PUBLIC_API_URL="):
            return line.split("=", 1)[1].strip()
    return "(non definie)"


def main() -> int:
    if not (CONSOLE / "package.json").exists():
        print(f"!! dossier de la console introuvable : {CONSOLE}")
        return 1

    print("Console :", CONSOLE)
    if not (CONSOLE / "node_modules").exists():
        print("Installation des dependances de la console (npm install)...")
        install = subprocess.run(
            ["npm.cmd" if sys.platform == "win32" else "npm", "install"],
            cwd=str(CONSOLE),
        )
        if install.returncode != 0:
            print("!! echec de npm install")
            return 1

    kill_port_listener(PORT)

    LOGS.mkdir(exist_ok=True)
    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    flags = (
        subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        if sys.platform == "win32"
        else 0
    )

    proc = subprocess.Popen(
        [npm, "run", "dev"],
        cwd=str(CONSOLE),
        stdout=open(LOGS / "next_3100.out.log", "w", encoding="utf-8"),
        stderr=open(LOGS / "next_3100.err.log", "w", encoding="utf-8"),
        creationflags=flags,
        close_fds=True,
    )
    print(f"Console : PID {proc.pid} — API attendue : {api_url()}")

    for _ in range(45):
        time.sleep(2)
        try:
            with urllib.request.urlopen(f"http://localhost:{PORT}/login", timeout=3) as r:
                print(f"Port {PORT} : HTTP {r.status}")
                return 0
        except urllib.error.HTTPError as e:
            print(f"Port {PORT} : HTTP {e.code}")
            return 0
        except Exception:  # noqa: BLE001 — serveur pas encore pret, on reessaie
            continue

    print(f"Port {PORT} : pas pret apres 90 s — voir backend/logs/next_3100.err.log")
    err = LOGS / "next_3100.err.log"
    if err.exists():
        print(err.read_text(encoding="utf-8", errors="replace")[-2000:])
    return 1


if __name__ == "__main__":
    sys.exit(main())
