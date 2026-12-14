#!/usr/bin/env python3
"""Arranque e recolha da VNF de monitorizacao na cadeia QoSI."""

import subprocess
import time


def checked(node, command):
    out, err, code = node.pexec(command)
    if code:
        raise RuntimeError(f"{node.name}: {' '.join(command)} falhou ({code}): {out}{err}")
    return out


def configure_classification(net):
    """Instala as regras nftables no router que implementa a VNF C."""
    checked(net["vc"], ["nft", "-f", "/etc/qosi/classificacao.nft"])


def configure_policing(net):
    """Instala os policers por classe no router que implementa a VNF P."""
    checked(net["vp"], ["bash", "/etc/qosi/configurar-policia.sh"])


def configure_firewall(net):
    """Instala a whitelist de acesso na VNF F, aplicada em baseline e QoS."""
    checked(net["vf"], ["nft", "-f", "/etc/qosi/firewall.nft"])


def _metrics_from_node(vm):
    command = ["python3", "-c",
               "from urllib.request import urlopen; "
               "print(urlopen('http://127.0.0.1:9100/metrics', timeout=1).read().decode())"]
    out, err, code = vm.pexec(command)
    if code:
        raise RuntimeError(err.strip() or out.strip() or "pedido HTTP a /metrics falhou")
    return out


def start_monitor(vm, log_file=None, timeout=10):
    """Inicia a captura na VM e espera até /metrics responder."""
    process = vm.popen(
        ["python3", "/usr/local/bin/qosi-monitor.py", "--interface", "vm-eth0"],
        stdout=log_file if log_file is not None else subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    deadline = time.monotonic() + timeout
    last_error = "a aguardar pelo exporter"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Exporter terminou com codigo {process.returncode}.")
        try:
            if "qosi_monitor_capture_up 1" in _metrics_from_node(vm):
                return process
            last_error = "tcpdump ainda nao confirmou captura"
        except (OSError, RuntimeError) as exc:
            last_error = str(exc)
        time.sleep(0.25)
    process.terminate()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=2)
    raise RuntimeError(f"VNF M nao ficou pronta em {timeout}s: {last_error}")


def read_metrics(vm):
    """Devolve o snapshot Prometheus atual da VNF M."""
    return _metrics_from_node(vm)


def collect_vnf_state(net, qos_enabled=False):
    """Recolhe configuracao ativa e contadores das VNFs apos cada ensaio."""
    state = {
        "firewall_nft": checked(
            net["vf"], ["nft", "list", "table", "inet", "Firewall"]),
        "monitor_interface": checked(net["vm"], ["ip", "-s", "link", "show", "dev", "vm-eth0"]),
    }
    if qos_enabled:
        state["classificacao_nft"] = checked(
            net["vc"], ["nft", "list", "table", "inet", "Classificacao"])
        state["policiamento_tc"] = checked(
            net["vp"], ["tc", "-s", "filter", "show", "dev", "vp-eth0", "ingress"])
    return state


def stop_monitor(process):
    """Termina o exporter antes de destruir o namespace da VM."""
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)
