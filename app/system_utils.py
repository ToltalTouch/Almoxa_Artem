from __future__ import annotations

import os
import socket
import sys
from pathlib import Path
from typing import Any

from app.certs import CUSTOM_DOMAIN, get_local_ips

BASE_DIR = Path(__file__).resolve().parent.parent


def get_startup_dir() -> Path | None:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def get_startup_vbs_path() -> Path | None:
    startup_dir = get_startup_dir()
    if not startup_dir:
        return None
    return startup_dir / "AlmoxarifadoArtemisia.vbs"


def _build_vbs_content() -> str:
    pythonw = BASE_DIR / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = Path(sys.executable)

    server_py = BASE_DIR / "server.py"
    workdir = str(BASE_DIR).replace('"', '""')
    cmd = f'""{pythonw}"" ""{server_py}""'
    return (
        'Set WshShell = CreateObject("WScript.Shell")\r\n'
        f'WshShell.CurrentDirectory = "{workdir}"\r\n'
        f'WshShell.Run "{cmd}", 0, False\r\n'
    )


def get_autostart_status() -> dict[str, Any]:
    vbs_path = get_startup_vbs_path()
    supported = os.name == "nt" and vbs_path is not None
    enabled = bool(supported and vbs_path and vbs_path.exists())
    return {
        "supported": supported,
        "enabled": enabled,
        "startup_file": str(vbs_path) if vbs_path else "",
    }


def set_autostart(enabled: bool) -> dict[str, Any]:
    vbs_path = get_startup_vbs_path()
    if os.name != "nt" or vbs_path is None:
        return {
            "supported": False,
            "enabled": False,
            "message": "Início automático disponível apenas no Windows.",
        }

    if enabled:
        vbs_path.parent.mkdir(parents=True, exist_ok=True)
        vbs_path.write_text(_build_vbs_content(), encoding="utf-8")
        return {
            "supported": True,
            "enabled": True,
            "startup_file": str(vbs_path),
            "message": "Início automático ativado! O servidor abrirá em segundo plano sempre que o computador ligar.",
        }

    if vbs_path.exists():
        vbs_path.unlink()
    return {
        "supported": True,
        "enabled": False,
        "startup_file": str(vbs_path),
        "message": "Início automático desativado.",
    }


def check_domain_resolution(domain: str = CUSTOM_DOMAIN) -> dict[str, Any]:
    lan_ips = set(get_local_ips()) | {"127.0.0.1"}
    try:
        resolved_ip = socket.gethostbyname(domain)
        points_here = resolved_ip in lan_ips
        return {
            "domain": domain,
            "resolved": True,
            "resolved_ip": resolved_ip,
            "points_here": points_here,
        }
    except OSError:
        return {
            "domain": domain,
            "resolved": False,
            "resolved_ip": "",
            "points_here": False,
        }
