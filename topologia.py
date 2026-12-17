#!/usr/bin/env python3
"""QoSI: topologia encaminhada, firewall e ensaios QoS opcionais.

Requer Linux, root, Containernet, Open vSwitch e a imagem qosi-vnf:phase1.
A firewall (vf) aplica-se sempre; --qos carrega classificacao (vc) e policers (vp).
"""

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from integracao.cadeia_vnfs import (
    configure_classification,
    configure_firewall,
    configure_policing,
    collect_vnf_state,
    read_metrics,
    start_monitor,
    stop_monitor,
)


IMAGE = "qosi-vnf:phase1"
SERVER_IP = "10.10.4.10"
LINK_BW_MBIT = 20
BOTTLENECK_BW_MBIT = 10
ADDRESSES = {
    "h1": {"h1-eth0": "10.10.1.11/24"},
    "h2": {"h2-eth0": "10.10.1.12/24"},
    "h3": {"h3-eth0": "10.10.1.13/24"},
    "vc": {"vc-eth0": "10.10.1.1/24", "vc-eth1": "10.10.12.1/30"},
    "vp": {"vp-eth0": "10.10.12.2/30", "vp-eth1": "10.10.23.1/30"},
    "vf": {"vf-eth0": "10.10.23.2/30", "vf-eth1": "10.10.34.1/30"},
    "vm": {"vm-eth0": "10.10.34.2/30", "vm-eth1": "10.10.4.1/24"},
    "srv": {"srv-eth0": "10.10.4.10/24"},
}
ROUTES = {
    "h1": [("default", "10.10.1.1")],
    "h2": [("default", "10.10.1.1")],
    "h3": [("default", "10.10.1.1")],
    "vc": [("10.10.23.0/30", "10.10.12.2"),
           ("10.10.4.0/24", "10.10.12.2")],
    "vp": [("10.10.1.0/24", "10.10.12.1"),
           ("10.10.4.0/24", "10.10.23.2")],
    "vf": [("10.10.1.0/24", "10.10.23.1"),
           ("10.10.4.0/24", "10.10.34.2")],
    "vm": [("10.10.1.0/24", "10.10.34.1"),
           ("10.10.23.0/30", "10.10.34.1")],
    "srv": [("default", "10.10.4.1")],
}
PROFILES = [
    {"name": "voip", "client": "h1", "port": 5001, "protocol": "UDP",
     "offered_rate": "100k", "payload_bytes": 160},
    {"name": "video", "client": "h2", "port": 5002, "protocol": "UDP",
     "offered_rate": "8M", "payload_bytes": 1200},
    {"name": "dados", "client": "h3", "port": 5201, "protocol": "TCP",
     "offered_rate": "saturacao", "payload_bytes": None},
]


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def validate_address_plan():
    """Detecta enderecos duplicados e gateways fora dos enlaces locais."""
    seen = set()
    for node, interfaces in ADDRESSES.items():
        networks = []
        for cidr in interfaces.values():
            interface = ipaddress.ip_interface(cidr)
            if interface.ip in seen:
                raise ValueError(f"Endereco duplicado: {interface.ip}")
            seen.add(interface.ip)
            networks.append(interface.network)
        for destination, gateway in ROUTES[node]:
            if destination != "default":
                ipaddress.ip_network(destination)
            if not any(ipaddress.ip_address(gateway) in net for net in networks):
                raise ValueError(f"Gateway {gateway} nao e local a {node}")


def preflight(image):
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        raise RuntimeError("Executa dentro do Ubuntu com sudo e o Python do venv.")
    for command in ("docker", "ovs-vsctl", "mnexec", "ip", "iperf3", "ping", "ss"):
        if shutil.which(command) is None:
            raise RuntimeError(f"Falta o comando {command}; conclui a instalacao do tutorial.")
    check = subprocess.run(["docker", "image", "inspect", image],
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if check.returncode:
        raise RuntimeError(f"Imagem {image} indisponivel. Executa: sudo docker build -t {image} .")
    containers = subprocess.run(["docker", "ps", "-a", "--format", "{{.Names}}"],
                                capture_output=True, text=True, check=True)
    expected = {"mn.vc", "mn.vp", "mn.vf", "mn.vm"}
    stale = sorted(expected.intersection(containers.stdout.splitlines()))
    if stale:
        names = " ".join(stale)
        raise RuntimeError(
            "Contentores Mininet antigos ocupam nomes necessarios: " + names + ". "
            "Confirma com sudo docker ps -a; se forem residuos deste projeto, remove apenas esses nomes: "
            "sudo docker rm -f " + names
        )
    check = subprocess.run(["ovs-vsctl", "show"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE, text=True)
    if check.returncode:
        raise RuntimeError("Open vSwitch nao responde. Verifica systemctl status openvswitch-switch.")


def checked(node, args):
    out, err, code = node.pexec(args)
    if code:
        raise RuntimeError(f"{node.name}: {' '.join(args)} falhou ({code}): {out}{err}")
    return out


def configure_qos(net):
    """Aplica classificacao C e policiamento P na cadeia de servico."""
    configure_classification(net)
    print("VNF C: regras de classificacao carregadas.", flush=True)
    configure_policing(net)
    print("VNF P: policers VoIP, video e Best Effort carregados.", flush=True)


def build_topology(net, image):
    """Cria extremos, cadeia Docker C/P/F/M e dois switches OVS."""
    h1, h2, h3, srv = [net.addHost(name, ip=None) for name in ("h1", "h2", "h3", "srv")]
    routers = []
    for name in ("vc", "vp", "vf", "vm"):
        routers.append(net.addDocker(
            name, ip=None, dimage=image, dcmd="/bin/bash", network_mode="none",
            cap_add=["NET_ADMIN", "NET_RAW"],
            sysctls={"net.ipv4.ip_forward": "1",
                     "net.ipv4.conf.all.rp_filter": "0",
                     "net.ipv4.conf.default.rp_filter": "0"}))
    vc, vp, vf, vm = routers
    s1, s2 = net.addSwitch("s1"), net.addSwitch("s2")
    for host in (h1, h2, h3):
        net.addLink(host, s1, bw=LINK_BW_MBIT, max_queue_size=100, intfName1=f"{host.name}-eth0")
    net.addLink(s1, vc, bw=LINK_BW_MBIT, max_queue_size=100, intfName2="vc-eth0")
    net.addLink(vc, vp, bw=LINK_BW_MBIT, max_queue_size=100, intfName1="vc-eth1", intfName2="vp-eth0")
    net.addLink(vp, vf, bw=LINK_BW_MBIT, max_queue_size=100, intfName1="vp-eth1", intfName2="vf-eth0")
    net.addLink(vf, vm, bw=LINK_BW_MBIT, max_queue_size=100, intfName1="vf-eth1", intfName2="vm-eth0")
    net.addLink(vm, s2, bw=BOTTLENECK_BW_MBIT, max_queue_size=100, intfName1="vm-eth1")
    net.addLink(s2, srv, bw=LINK_BW_MBIT, max_queue_size=100, intfName2="srv-eth0")
    net.start()
    for name, interfaces in ADDRESSES.items():
        node = net[name]
        for interface, address in interfaces.items():
            node.setIP(address, intf=interface)
            checked(node, ["ethtool", "-K", interface, "tso", "off", "gso", "off", "gro", "off"])
        for destination, gateway in ROUTES[name]:
            checked(node, ["ip", "route", "replace", destination, "via", gateway])
    for router in routers:
        if checked(router, ["sysctl", "-n", "net.ipv4.ip_forward"]).strip() != "1":
            raise RuntimeError(f"Encaminhamento IPv4 nao esta ativo em {router.name}")


def connectivity(net):
    """Verifica os tres caminhos de ida e tres de retorno sem testar a Internet."""
    records = []
    for client in ("h1", "h2", "h3"):
        client_ip = str(ipaddress.ip_interface(ADDRESSES[client][f"{client}-eth0"]).ip)
        for origin, destination in ((client, SERVER_IP), ("srv", client_ip)):
            out, err, code = net[origin].pexec(["ping", "-n", "-c", "3", "-W", "2", destination])
            records.append({"origin": origin, "destination": destination,
                            "exit_code": code, "output": out + err})
            print(f"{origin} -> {destination}: {'OK' if code == 0 else 'FALHOU'}", flush=True)
    return records


def firewall_block_probe(net):
    """Confirma que uma porta TCP fora da whitelist e bloqueada pela firewall."""
    port = 5003
    server_code = (
        "import socket,time; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, "
        "socket.SO_REUSEADDR,1); s.bind(('0.0.0.0',5003)); s.listen(1); "
        "time.sleep(15)"
    )
    server = net["srv"].popen(["python3", "-c", server_code],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if server.poll() is not None:
                raise RuntimeError("Servidor temporario TCP/5003 terminou inesperadamente.")
            listeners = checked(net["srv"], ["ss", "-H", "-ltn"])
            if any(row.split()[3].endswith(f":{port}") for row in listeners.splitlines()
                   if len(row.split()) >= 4):
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("Nao foi possivel iniciar o servidor temporario TCP/5003.")

        probe_code = (
            "import socket,sys\n"
            "s=socket.socket(); s.settimeout(2)\n"
            "try:\n"
            "    s.connect(('10.10.4.10',5003))\n"
            "except TimeoutError:\n"
            "    print('BLOCKED'); sys.exit(0)\n"
            "except OSError as error:\n"
            "    print(f'PROBE_ERROR errno={error.errno}: {error}'); sys.exit(2)\n"
            "else:\n"
            "    print('UNEXPECTEDLY_ALLOWED'); sys.exit(1)\n"
        )
        out, err, code = net["h1"].pexec(["python3", "-c", probe_code])
        result = {"origin": "h1", "destination": f"{SERVER_IP}:{port}/tcp",
                  "exit_code": code, "output": out + err}
        print(f"Firewall TCP/{port}: {'BLOQUEADO (OK)' if code == 0 else 'PERMITIDO (FALHA)'}",
              flush=True)
        if code:
            raise RuntimeError("A firewall deixou passar TCP/5003, que deveria bloquear.")
        return result
    finally:
        stop_process(server)


def stop_process(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def ensure_listening(server, ports, processes):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if any(process.poll() is not None for process in processes):
            raise RuntimeError("Um servidor iperf3 terminou antes do teste; consulta os ficheiros stderr.")
        out = checked(server, ["ss", "-H", "-ltn"])
        found = {int(row.split()[3].rsplit(":", 1)[-1]) for row in out.splitlines()
                 if len(row.split()) >= 4 and row.split()[3].rsplit(":", 1)[-1].isdigit()}
        if set(ports) <= found:
            return
        time.sleep(0.2)
    raise RuntimeError("Os tres servidores iperf3 nao ficaram prontos em 15 segundos.")


def demo(net, args, check_records):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    output = Path(args.output).expanduser().resolve() / stamp
    output.mkdir(parents=True, exist_ok=False)
    print(f"Resultados: {output}", flush=True)
    (output / "conectividade.txt").write_text(
        "\n".join(f"{r['origin']} -> {r['destination']} (exit={r['exit_code']})\n{r['output']}"
                  for r in check_records), encoding="utf-8")
    phase = ("QoS: classificacao, policiamento e firewall" if args.qos
             else "Baseline com firewall e sem politicas de classificacao/policiamento")
    metadata = {"started_utc": utc_now(), "phase": phase,
                "duration_seconds": args.duration, "omit_seconds": 0,
                "image": args.image, "server_ip": SERVER_IP, "addresses": ADDRESSES,
                "routes": ROUTES, "bottleneck_mbit_s": 10,
                "profiles": PROFILES, "processes": {}, "success": False,
                "monitor": {"enabled": True, "endpoint": "http://127.0.0.1:9100/metrics",
                            "snapshot": "monitor_metrics.txt"},
                "firewall": {"enabled": True, "allowed_udp_ports": [5001, 5002],
                             "allowed_tcp_ports": [5001, 5002, 5201],
                             "blocked_probe_tcp_port": 5003}}
    processes = []
    monitor = None
    success = False
    try:
        monitor_log = (output / "monitor.log").open("wb")
        try:
            monitor = start_monitor(net["vm"], log_file=monitor_log)
        except Exception:
            monitor_log.close()
            raise
        with ExitStack() as files:
            server_processes = []
            for profile in PROFILES:
                name, port = profile["name"], profile["port"]
                argv = ["iperf3", "-s", "-1", "-p", str(port), "-J"]
                stdout = files.enter_context((output / f"{name}_servidor.json").open("wb"))
                stderr = files.enter_context((output / f"{name}_servidor.stderr.txt").open("wb"))
                process = net["srv"].popen(argv, stdout=stdout, stderr=stderr)
                processes.append(process)
                server_processes.append(process)
                metadata["processes"][f"{name}_servidor"] = {"command": argv, "pid": process.pid}
            ensure_listening(net["srv"], [p["port"] for p in PROFILES], server_processes)

            client_processes = []
            for profile in PROFILES:
                # Evita disputar a troca inicial UDP com a rajada dos outros fluxos.
                time.sleep(1)
                name = profile["name"]
                argv = ["iperf3", "-c", SERVER_IP, "-p", str(profile["port"]),
                        "-t", str(args.duration), "-J", "--get-server-output"]
                if profile["protocol"] == "UDP":
                    argv += ["-u", "-b", profile["offered_rate"], "-l", str(profile["payload_bytes"])]
                stdout = files.enter_context((output / f"{name}_cliente.json").open("wb"))
                stderr = files.enter_context((output / f"{name}_cliente.stderr.txt").open("wb"))
                process = net[profile["client"]].popen(argv, stdout=stdout, stderr=stderr)
                processes.append(process)
                client_processes.append(process)
                metadata["processes"][f"{name}_cliente"] = {"command": argv, "pid": process.pid,
                                                                          "started_utc": utc_now()}
            # O ping e uma sonda RTT separada; nao mede atraso unidirecional VoIP.
            ping_out = files.enter_context((output / "ping_rtt.txt").open("wb"))
            ping = net["h1"].popen(["ping", "-n", "-i", "0.2", "-w", str(args.duration), SERVER_IP],
                                   stdout=ping_out, stderr=subprocess.STDOUT)
            processes.append(ping)
            metadata["processes"]["ping"] = {"pid": ping.pid}
            deadline = time.monotonic() + args.duration + 30
            for process in client_processes:
                process.wait(timeout=max(1, deadline - time.monotonic()))
            for process in server_processes + [ping]:
                process.wait(timeout=max(1, deadline - time.monotonic()))
            success = all(p.returncode == 0 for p in processes)
            for profile, server_process, client_process in zip(PROFILES, server_processes, client_processes):
                for role, process in (("servidor", server_process), ("cliente", client_process)):
                    metadata["processes"][f"{profile['name']}_{role}"]["exit_code"] = process.returncode
            metadata["processes"]["ping"]["exit_code"] = ping.returncode
            # Exit code zero nao e suficiente: validar que os JSON nao reportam erro.
            for profile in PROFILES:
                for role in ("cliente", "servidor"):
                    path = output / f"{profile['name']}_{role}.json"
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if data.get("error") or "end" not in data:
                        success = False
                        metadata.setdefault("errors", []).append(f"Resultado incompleto ou erro: {path.name}")
    except (OSError, RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        metadata.setdefault("errors", []).append(str(exc))
        print(f"Ensaio incompleto: {exc}", file=sys.stderr, flush=True)
    finally:
        if monitor is not None:
            try:
                (output / "monitor_metrics.txt").write_text(read_metrics(net["vm"]), encoding="utf-8")
            except (OSError, RuntimeError) as exc:
                metadata.setdefault("errors", []).append(f"Falha a recolher metricas: {exc}")
                success = False
            try:
                state = collect_vnf_state(net, qos_enabled=args.qos)
                (output / "estado_vnfs.txt").write_text(
                    "\n\n".join(f"## {name}\n{text}" for name, text in state.items()) + "\n",
                    encoding="utf-8")
            except (OSError, RuntimeError) as exc:
                metadata.setdefault("errors", []).append(f"Falha a recolher estado das VNFs: {exc}")
                success = False
            stop_monitor(monitor)
            monitor_log.close()
        for process in processes:
            stop_process(process)
        metadata["finished_utc"] = utc_now()
        metadata["success"] = success
        (output / "metadados.json").write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        # sudo cria os ficheiros; devolve apenas esta pasta nova ao utilizador.
        if os.environ.get("SUDO_UID", "").isdigit() and os.environ.get("SUDO_GID", "").isdigit():
            uid, gid = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
            for path in list(output.iterdir()) + [output]:
                os.chown(path, uid, gid)
    print("Ensaio concluido." if success else "Ensaio falhou; consulta metadados e stderr.", flush=True)
    return success


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Testar conectividade bilateral e sair.")
    mode.add_argument("--demo", action="store_true", help="Gerar tres fluxos concorrentes e guardar resultados.")
    parser.add_argument("--qos", action="store_true",
                        help="Carregar classificacao C e policiamento P; a firewall F esta sempre ativa.")
    parser.add_argument("--duration", type=int, default=60, help="Duracao de cada fluxo piloto em segundos (60).")
    parser.add_argument("--output", default="resultados", help="Pasta base para resultados do --demo.")
    parser.add_argument("--image", default=IMAGE, help="Imagem local Docker para os tres routers.")
    args = parser.parse_args()
    if args.duration < 5:
        parser.error("--duration deve ser pelo menos 5 segundos.")
    validate_address_plan()
    preflight(args.image)
    try:
        from mininet.net import Containernet
        from mininet.node import OVSBridge
        from mininet.link import TCLink
        from mininet.cli import CLI
        from mininet.log import setLogLevel
    except ImportError as exc:
        raise RuntimeError("Falta Containernet neste Python. Usa o executavel do venv do tutorial.") from exc
    setLogLevel("info")
    net = Containernet(controller=None, switch=OVSBridge, link=TCLink, build=False)
    try:
        build_topology(net, args.image)
        configure_firewall(net)
        print("VNF F: firewall com whitelist de servicos carregada.", flush=True)
        if args.qos:
            configure_qos(net)
            print("\nQoS ativa: classificacao em vc, policiamento em vp e firewall em vf.")
        else:
            print("\nBaseline: firewall ativa; sem classificacao nem policiamento QoS.")
        print(f"h1/h2/h3 -> s1 -> vc -> vp -> vf -> vm -> s2 -> srv ({SERVER_IP}); gargalo {BOTTLENECK_BW_MBIT} Mbit/s.\n")
        records = connectivity(net)
        if not all(record["exit_code"] == 0 for record in records):
            raise RuntimeError("Conectividade falhou. Nao executar medicoes ate corrigir os caminhos.")
        records.append(firewall_block_probe(net))
        if args.check:
            return 0
        if args.demo:
            return 0 if demo(net, args, records) else 1
        monitor = start_monitor(net["vm"])
        print("VNF M ativa: http://127.0.0.1:9100/metrics (no namespace da VM).")
        print("CLI: nodes, net, dump; h1 ping -c 3 10.10.4.10; vc ip route; exit.\n")
        try:
            CLI(net)
        finally:
            stop_monitor(monitor)
        return 0
    finally:
        net.stop()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nInterrompido pelo utilizador.", file=sys.stderr)
        sys.exit(130)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        sys.exit(1)

