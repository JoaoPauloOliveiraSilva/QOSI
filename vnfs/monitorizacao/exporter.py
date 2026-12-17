#!/usr/bin/env python3

import argparse
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


# ToS 0xb8 = DSCP 46; ToS 0x88 = DSCP 34; ToS 0x00 = DSCP 0.
DSCP_TO_CLASS = {
    46: "voip",
    34: "video",
    0: "best_effort",
}

# Exemplo reconhecido:
# IP (tos 0x88, ttl 62, ..., proto UDP (17), length 1228)
PACKET_RE = re.compile(
    r"\bIP\s+\(tos\s+(0x[0-9a-fA-F]+),.*?\blength\s+(\d+)\)"
)

STATE_LOCK = threading.Lock()
CAPTURE_UP = 0

# Cada entrada guarda [pacotes, bytes IP].
COUNTERS = {
    (traffic_class, dscp): [0, 0]
    for dscp, traffic_class in DSCP_TO_CLASS.items()
}


def parse_packet_line(line: str) -> tuple[int, int] | None:
    """Extrai o DSCP e o tamanho IP de uma linha IPv4 do tcpdump."""
    match = PACKET_RE.search(line)

    if match is None:
        return None

    try:
        tos = int(match.group(1), 16)
        ip_length = int(match.group(2))
    except ValueError:
        return None

    dscp = tos >> 2
    return dscp, ip_length


def record_packet(dscp: int, ip_length: int) -> None:
    """Atualiza os contadores da classe correspondente."""
    traffic_class = DSCP_TO_CLASS.get(dscp, "other")
    key = (traffic_class, dscp)

    with STATE_LOCK:
        if key not in COUNTERS:
            COUNTERS[key] = [0, 0]

        COUNTERS[key][0] += 1
        COUNTERS[key][1] += ip_length


def render_metrics() -> str:
    """Gera o conteúdo no formato de exposição do Prometheus."""
    with STATE_LOCK:
        capture_up = CAPTURE_UP
        snapshot = {
            key: values.copy()
            for key, values in COUNTERS.items()
        }

    lines = [
        "# HELP qosi_monitor_capture_up 1 se o tcpdump está em execução.",
        "# TYPE qosi_monitor_capture_up gauge",
        f"qosi_monitor_capture_up {capture_up}",
        "# HELP qosi_monitor_packets_total Pacotes IPv4 capturados.",
        "# TYPE qosi_monitor_packets_total counter",
        "# HELP qosi_monitor_ip_bytes_total Bytes IP capturados, sem cabeçalhos Ethernet.",
        "# TYPE qosi_monitor_ip_bytes_total counter",
    ]

    for (traffic_class, dscp), (packets, ip_bytes) in sorted(snapshot.items()):
        labels = f'traffic_class="{traffic_class}",dscp="{dscp}"'
        lines.append(
            f"qosi_monitor_packets_total{{{labels}}} {packets}"
        )
        lines.append(
            f"qosi_monitor_ip_bytes_total{{{labels}}} {ip_bytes}"
        )

    return "\n".join(lines) + "\n"


class MetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/health":
            body = b"ok\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
        elif self.path == "/metrics":
            body = render_metrics().encode("utf-8")
            self.send_response(200)
            self.send_header(
                "Content-Type",
                "text/plain; version=0.0.4; charset=utf-8",
            )
        else:
            body = b"Use /metrics ou /health\n"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")

        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_string: str, *args) -> None:
        # Evita imprimir uma linha no terminal a cada pedido HTTP.
        pass


def capture_packets(interface: str) -> None:
    global CAPTURE_UP

    command = [
        "tcpdump",
        "-l",           # Produz a saída linha a linha.
        "-n",           # Não resolve nomes DNS.
        "-Q", "in",     # Captura pacotes que entram na interface.
        "-i", interface,
        "-vv",
        "ip",           # Apenas tráfego IPv4.
    ]

    print(f"A iniciar captura em {interface}...", flush=True)

    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except FileNotFoundError as error:
        raise RuntimeError(
            "tcpdump não foi encontrado. Confirma se está instalado no container."
        ) from error

    try:
        if process.stdout is not None:
            for line in process.stdout:
                if "listening on " in line.lower():
                    with STATE_LOCK:
                        CAPTURE_UP = 1
                    print(line.rstrip(), flush=True)
                    continue

                parsed = parse_packet_line(line)

                if parsed is None:
                    # Mostra erros de arranque do tcpdump, se existirem.
                    if line.lower().startswith("tcpdump:"):
                        print(line.rstrip(), flush=True)
                    continue

                dscp, ip_length = parsed
                record_packet(dscp, ip_length)

        return_code = process.wait()

        if return_code != 0:
            print(
                f"tcpdump terminou com código {return_code}.",
                flush=True,
            )
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

        with STATE_LOCK:
            CAPTURE_UP = 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Monitoriza tráfego IPv4 e expõe métricas para Prometheus."
    )
    parser.add_argument(
        "--interface",
        default="vm-eth0",
        help="Interface a monitorizar (predefinição: vm-eth0).",
    )
    parser.add_argument(
        "--listen",
        default="0.0.0.0",
        help="Endereço onde o exporter aceita pedidos HTTP.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=9100,
        help="Porta HTTP do exporter (predefinição: 9100).",
    )
    args = parser.parse_args()

    server = ThreadingHTTPServer(
        (args.listen, args.port),
        MetricsHandler,
    )
    server_thread = threading.Thread(
        target=server.serve_forever,
        daemon=True,
    )
    server_thread.start()

    print(
        f"Métricas disponíveis em http://{args.listen}:{args.port}/metrics",
        flush=True,
    )

    try:
        capture_packets(args.interface)
    except KeyboardInterrupt:
        print("\nA parar o monitor...", flush=True)
    except RuntimeError as error:
        print(f"Erro: {error}", flush=True)
    finally:
        with STATE_LOCK:
            global CAPTURE_UP
            CAPTURE_UP = 0

        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
