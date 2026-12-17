#!/usr/bin/env python3
"""Executa varias repeticoes comparaveis de baseline e QoS na VM."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def restore_owner(path):
    """Devolve pastas/ficheiros criados por sudo ao utilizador que o invocou."""
    uid = os.environ.get("SUDO_UID", "")
    gid = os.environ.get("SUDO_GID", "")
    if uid.isdigit() and gid.isdigit():
        os.chown(path, int(uid), int(gid))


def run_condition(condition, iteration, repetitions, duration, output):
    condition_dir = output / condition
    condition_dir.mkdir(parents=True, exist_ok=True)
    restore_owner(condition_dir)
    failed = False
    before = {path.name for path in condition_dir.iterdir() if path.is_dir()}
    command = [sys.executable, str(ROOT / "topologia.py"), "--demo",
               "--duration", str(duration), "--output", str(condition_dir)]
    if condition == "qos":
        command.append("--qos")
    print(f"\n[{condition} {iteration}/{repetitions}] {' '.join(command)}", flush=True)
    completed = subprocess.run(command, cwd=ROOT, check=False)
    created = sorted((path for path in condition_dir.iterdir()
                      if path.is_dir() and path.name not in before),
                     key=lambda path: path.stat().st_mtime)
    if completed.returncode != 0 or len(created) != 1:
        print(f"Falha no ensaio {condition} {iteration}; codigo={completed.returncode}.",
              file=sys.stderr, flush=True)
        return True
    run_dir = created[0]
    try:
        metadata = json.loads((run_dir / "metadados.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Metadados ausentes em {run_dir}: {exc}", file=sys.stderr)
        return True
    if not metadata.get("success"):
        print(f"Execucao marcada como incompleta: {run_dir}", file=sys.stderr)
        return True
    summary = subprocess.run([sys.executable, str(ROOT / "resumir_resultados.py"),
                              str(run_dir)], cwd=ROOT, check=False)
    metadata_path = run_dir / "metadados.json"
    if summary.returncode or not (run_dir / "resumo.csv").is_file():
        failed = True
        metadata["success"] = False
        metadata.setdefault("errors", []).append(
            "Falha ao gerar resumo.csv; execucao excluida da comparacao.")
        metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
                                 encoding="utf-8")
        restore_owner(metadata_path)
    else:
        restore_owner(run_dir / "resumo.csv")
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=5,
                        help="Numero de repeticoes por condicao (predefinicao: 5).")
    parser.add_argument("--duration", type=int, default=60,
                        help="Duracao de cada fluxo, em segundos (predefinicao: 60).")
    parser.add_argument("--output", type=Path, default=ROOT / "resultados",
                        help="Pasta onde criar baseline/ e qos/.")
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error("--repetitions tem de ser pelo menos 1")
    if args.duration < 5:
        parser.error("--duration tem de ser pelo menos 5")
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        parser.error("Executa no Ubuntu com sudo e o Python do venv Containernet")
    output = args.output.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    restore_owner(output)
    failed = False
    for iteration in range(1, args.repetitions + 1):
        order = ("baseline", "qos") if iteration % 2 else ("qos", "baseline")
        for condition in order:
            failed |= run_condition(condition, iteration, args.repetitions,
                                    args.duration, output)
    print(f"\nExperiencias guardadas em: {output}")
    print("Compara-as com: python3 analise/comparar_resultados.py "
          f"{output / 'baseline'} {output / 'qos'}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
