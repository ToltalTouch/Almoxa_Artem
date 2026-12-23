from __future__ import annotations

import asyncio
import os
import socket
import sys
from pathlib import Path

import uvicorn

from app.certs import CUSTOM_DOMAIN, ensure_self_signed_cert, get_local_ips
from app.database import DATA_DIR, init_db
from app.main import HTTP_PORT, HTTPS_PORT, RUNTIME_PORTS, app
from app.system_utils import check_domain_resolution


def _ensure_headless_streams() -> bool:
    """When launched via pythonw.exe (autostart), redirect None stdout/stderr to a log file."""
    headless = sys.stdout is None or sys.stderr is None
    if headless:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        log_path = DATA_DIR / "server.log"
        log_file = open(log_path, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = log_file
        if sys.stderr is None:
            sys.stderr = log_file
    return headless


def _is_port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


def _fmt_url(scheme: str, host: str, port: int) -> str:
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{port}"


def print_banner(
    lan_ips: list[str],
    http_ports: list[int],
    https_ports: list[int],
    cert_ok: bool,
) -> None:
    primary_http = 80 if 80 in http_ports else http_ports[0]
    primary_https = (443 if 443 in https_ports else https_ports[0]) if https_ports else None
    domain_info = check_domain_resolution(CUSTOM_DOMAIN)

    line = "=" * 68
    print()
    print(line)
    print("   ARTEMÍSIA PAPELARIA ALTERNATIVA — ALMOXARIFADO ATIVO")
    print(line)
    print()
    print("  [DOMÍNIO PERSONALIZADO]")
    if primary_https is not None:
        print(f"    • {_fmt_url('https', CUSTOM_DOMAIN, primary_https)}")
    print(f"    • {_fmt_url('http', CUSTOM_DOMAIN, primary_http)}")
    if not domain_info["points_here"]:
        print("      (Execute 'configurar_dominio_local.bat' como Admin para ativar neste PC)")
    print()
    print("  [COMPUTADOR LOCAL]")
    print(f"    • {_fmt_url('http', 'localhost', primary_http)}")
    if cert_ok and primary_https is not None:
        print(f"    • {_fmt_url('https', 'localhost', primary_https)}")
    print()
    print("  [ACESSO NA REDE (CELULAR / OUTROS COMPUTADORES)]")
    if lan_ips:
        for ip in lan_ips:
            if cert_ok and primary_https is not None:
                print(f"    • CELULAR (Câmera liberada): {_fmt_url('https', ip, primary_https)}")
            print(f"    • HTTP simples:              {_fmt_url('http', ip, primary_http)}")
    else:
        print("    • Nenhum IP de rede local detectado. Verifique o Wi-Fi/cabo.")
    print()
    print(f"  Portas ativas — HTTP: {http_ports} | HTTPS: {https_ports}")
    print("  Pressione CTRL+C para encerrar o servidor.")
    print(line)
    print()


async def run_servers(headless: bool) -> None:
    init_db()
    lan_ips = get_local_ips()

    cert_file = None
    key_file = None
    cert_ok = False
    try:
        cert_file, key_file = ensure_self_signed_cert()
        cert_ok = True
    except Exception as exc:
        print(f"[AVISO] Não foi possível gerar certificado HTTPS: {exc}", file=sys.stderr)

    # Prefer standard ports 80/443 for clean URLs (e.g. https://almoxarifadoartemisia.com)
    # and also keep 8000/8443 active for compatibility.
    http_ports: list[int] = []
    for p in (80, HTTP_PORT):
        if p not in http_ports and _is_port_free(p):
            http_ports.append(p)
    if not http_ports:
        http_ports = [HTTP_PORT]

    https_ports: list[int] = []
    if cert_ok:
        for p in (443, HTTPS_PORT):
            if p not in https_ports and _is_port_free(p):
                https_ports.append(p)

    RUNTIME_PORTS["http"] = http_ports
    RUNTIME_PORTS["https"] = https_ports or [HTTPS_PORT]

    print_banner(lan_ips, http_ports, https_ports, cert_ok)

    servers: list[uvicorn.Server] = []
    log_level = os.environ.get("ALMOX_LOG_LEVEL", "warning")
    use_colors = not headless

    for port in http_ports:
        servers.append(
            uvicorn.Server(
                uvicorn.Config(
                    app,
                    host="0.0.0.0",
                    port=port,
                    log_level=log_level,
                    use_colors=use_colors,
                )
            )
        )

    if cert_ok and cert_file and key_file:
        for port in https_ports:
            servers.append(
                uvicorn.Server(
                    uvicorn.Config(
                        app,
                        host="0.0.0.0",
                        port=port,
                        ssl_certfile=str(cert_file),
                        ssl_keyfile=str(key_file),
                        log_level=log_level,
                        use_colors=use_colors,
                    )
                )
            )

    for srv in servers:
        srv.install_signal_handlers = lambda: None  # type: ignore[method-assign]

    tasks = [asyncio.create_task(srv.serve()) for srv in servers]
    try:
        await asyncio.gather(*tasks)
    except (KeyboardInterrupt, asyncio.CancelledError):
        for srv in servers:
            srv.should_exit = True
        await asyncio.gather(*tasks, return_exceptions=True)


def main() -> None:
    headless = _ensure_headless_streams()
    try:
        asyncio.run(run_servers(headless))
    except KeyboardInterrupt:
        print("\nServidor encerrado com sucesso.")


if __name__ == "__main__":
    main()
