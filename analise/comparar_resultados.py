#!/usr/bin/env python3
"""Resume repeticoes validas de baseline/QoS e gera um SVG de debito."""

import argparse
import csv
import json
from pathlib import Path
import re
import statistics


PROFILES = ("voip", "video", "dados")
CONDITIONS = ("baseline", "qos")
PING_RTT_RE = re.compile(
    r"(?:rtt min/avg/max/mdev|round-trip min/avg/max/stddev)\s*=\s*"
    r"[\d.]+/([\d.]+)/[\d.]+/([\d.]+)\s*ms"
)
PING_LOSS_RE = re.compile(r"([\d.]+)%\s+packet loss")


def load_runs(folder):
    runs = []
    for metadata_path in sorted(folder.glob("*/metadados.json")):
        run_dir = metadata_path.parent
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if not metadata.get("success"):
                continue
            with (run_dir / "resumo.csv").open(newline="", encoding="utf-8") as stream:
                rows = {row["perfil"]: row for row in csv.DictReader(stream)}
            runs.append((run_dir, rows))
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            print(f"Ignorada {run_dir}: {exc}")
    return runs


def numeric(rows, key):
    values = []
    for row in rows:
        try:
            value = float(row.get(key, ""))
        except (TypeError, ValueError):
            continue
        if value == value and abs(value) != float("inf"):
            values.append(value)
    return values


def mean_and_std(values):
    return (statistics.mean(values), statistics.stdev(values) if len(values) > 1 else 0.0)


def write_svg(path, summaries):
    width, height = 960, 520
    left, top, chart_width, chart_height = 90, 75, 820, 330
    peak = max((item["throughput_mean"] + item["throughput_std"]
                for values in summaries.values() for item in values.values()
                if item["n_throughput"]), default=1.0)
    scale_max = max(1.0, peak * 1.15)
    colors = {"baseline": "#7698c7", "qos": "#e38b45"}
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<style>text{font-family:Arial,sans-serif;fill:#222}.small{font-size:13px}</style>',
             '<text x="480" y="32" text-anchor="middle" font-size="21">Debito medio recebido por fluxo</text>',
             '<text x="24" y="240" transform="rotate(-90 24 240)" text-anchor="middle">Mbit/s</text>']
    for tick in range(6):
        value = scale_max * tick / 5
        y = top + chart_height - chart_height * tick / 5
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + chart_width}" y2="{y:.1f}" stroke="#ddd"/>')
        parts.append(f'<text class="small" x="{left - 12}" y="{y + 4:.1f}" text-anchor="end">{value:.1f}</text>')
    group_width = chart_width / len(PROFILES)
    bar_width = 70
    for i, profile in enumerate(PROFILES):
        center = left + group_width * (i + 0.5)
        parts.append(f'<text x="{center:.1f}" y="{top + chart_height + 28}" text-anchor="middle">{profile}</text>')
        for offset, condition in ((-bar_width / 2, "baseline"), (bar_width / 2, "qos")):
            item = summaries[condition][profile]
            x = center + offset - bar_width / 2
            if item["n_throughput"]:
                bar_height = chart_height * item["throughput_mean"] / scale_max
                y = top + chart_height - bar_height
                parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_width}" '
                             f'height="{bar_height:.1f}" fill="{colors[condition]}"/>')
                error = chart_height * item["throughput_std"] / scale_max
                parts.append(f'<line x1="{center + offset:.1f}" y1="{y - error:.1f}" '
                             f'x2="{center + offset:.1f}" y2="{y + error:.1f}" stroke="#222"/>')
                parts.append(f'<text class="small" x="{center + offset:.1f}" y="{max(top - 3, y - error - 6):.1f}" '
                             f'text-anchor="middle">{item["throughput_mean"]:.2f}</text>')
    for i, condition in enumerate(CONDITIONS):
        x = 340 + i * 170
        parts.append(f'<rect x="{x}" y="470" width="18" height="18" fill="{colors[condition]}"/>')
        parts.append(f'<text x="{x + 25}" y="484">{condition}</text>')
    parts.append('<text class="small" x="480" y="510" text-anchor="middle">Barras: media; linhas: desvio-padrao; numeros: Mbit/s</text>')
    parts.append('</svg>')
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def read_ping_summary(run_dir):
    """Lê a média RTT e a perda ICMP resumidas pelo ping Linux."""
    try:
        text = (run_dir / "ping_rtt.txt").read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"Sem ping_rtt.txt em {run_dir}: {exc}")
        return None
    rtt_match = PING_RTT_RE.search(text)
    loss_match = PING_LOSS_RE.search(text)
    if not rtt_match or not loss_match:
        print(f"Resumo RTT/perda ausente em {run_dir}")
        return None
    return {
        "rtt_avg_ms": float(rtt_match.group(1)),
        "rtt_mdev_ms": float(rtt_match.group(2)),
        "packet_loss_percent": float(loss_match.group(1)),
    }


def summarize_ping(runs):
    values = [stats for run_dir, _rows in runs
              if (stats := read_ping_summary(run_dir)) is not None]
    rtt = [item["rtt_avg_ms"] for item in values]
    loss = [item["packet_loss_percent"] for item in values]
    return {
        "n": len(values),
        "rtt_mean": statistics.mean(rtt) if rtt else "",
        "rtt_std": statistics.stdev(rtt) if len(rtt) > 1 else (0.0 if rtt else ""),
        "ping_loss_mean": statistics.mean(loss) if loss else "",
    }


def write_ping_svg(path, summaries):
    """Desenha a média RTT h1-servidor por condição e o desvio entre execuções."""
    width, height = 720, 440
    left, top, chart_width, chart_height = 100, 65, 540, 285
    peak = max((item["rtt_mean"] + item["rtt_std"]
                for item in summaries.values() if item["n"]), default=1.0)
    scale_max = max(1.0, peak * 1.15)
    colors = {"baseline": "#7698c7", "qos": "#e38b45"}
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#222}.small{font-size:13px}</style>',
        '<text x="360" y="30" text-anchor="middle" font-size="20">RTT medio h1-servidor sob carga concorrente</text>',
        '<text x="25" y="210" transform="rotate(-90 25 210)" text-anchor="middle">ms</text>',
    ]
    for tick in range(6):
        value = scale_max * tick / 5
        y = top + chart_height - chart_height * tick / 5
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + chart_width}" y2="{y:.1f}" stroke="#ddd"/>')
        parts.append(f'<text class="small" x="{left - 12}" y="{y + 4:.1f}" text-anchor="end">{value:.1f}</text>')
    centers = {"baseline": left + chart_width * 0.33, "qos": left + chart_width * 0.67}
    for condition in CONDITIONS:
        item = summaries[condition]
        center = centers[condition]
        if item["n"] and item["rtt_mean"] != "":
            bar_width = 100
            bar_height = chart_height * item["rtt_mean"] / scale_max
            y = top + chart_height - bar_height
            parts.append(f'<rect x="{center - bar_width / 2:.1f}" y="{y:.1f}" width="{bar_width}" height="{bar_height:.1f}" fill="{colors[condition]}"/>')
            error = chart_height * item["rtt_std"] / scale_max
            parts.append(f'<line x1="{center:.1f}" y1="{y - error:.1f}" x2="{center:.1f}" y2="{y + error:.1f}" stroke="#222"/>')
            parts.append(f'<text class="small" x="{center:.1f}" y="{max(top - 3, y - error - 6):.1f}" text-anchor="middle">{item["rtt_mean"]:.2f} ms</text>')
        parts.append(f'<text x="{center:.1f}" y="{top + chart_height + 28}" text-anchor="middle">{condition} (n={item["n"]})</text>')
    parts.append('<text class="small" x="360" y="410" text-anchor="middle">Barras: media do RTT por execução; linhas: desvio-padrão entre execuções</text>')
    parts.append('</svg>')
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="Pasta resultados/baseline")
    parser.add_argument("qos", type=Path, help="Pasta resultados/qos")
    parser.add_argument("--output", type=Path, default=Path("analise/figuras"),
                        help="Pasta de saida para CSV e SVG")
    args = parser.parse_args()
    folders = {"baseline": args.baseline, "qos": args.qos}
    all_runs = {condition: load_runs(folder) for condition, folder in folders.items()}
    if not any(all_runs.values()):
        parser.error("Nao foram encontradas execucoes validas com metadados.json e resumo.csv")
    summaries = {condition: {} for condition in CONDITIONS}
    for condition, runs in all_runs.items():
        for profile in PROFILES:
            rows = [run[1][profile] for run in runs if profile in run[1]]
            good = [row for row in rows if row.get("status") == "OK"]
            throughput = numeric(good, "debito_recebido_Mbit_s")
            jitter = numeric(good, "jitter_ms")
            loss = numeric(good, "perda_percent")
            mean, std = mean_and_std(throughput) if throughput else ("", "")
            summaries[condition][profile] = {
                "n_throughput": len(throughput), "throughput_mean": mean,
                "throughput_std": std,
                "jitter_mean": statistics.mean(jitter) if jitter else "",
                "loss_mean": statistics.mean(loss) if loss else "",
            }

    args.output.mkdir(parents=True, exist_ok=True)
    csv_path = args.output / "comparacao.csv"
    fields = ["condicao", "perfil", "n", "debito_medio_Mbit_s", "debito_desvio_padrao_Mbit_s",
              "jitter_medio_ms", "perda_media_percent"]
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for condition in CONDITIONS:
            for profile in PROFILES:
                item = summaries[condition][profile]
                writer.writerow({"condicao": condition, "perfil": profile,
                                 "n": item["n_throughput"],
                                 "debito_medio_Mbit_s": item["throughput_mean"],
                                 "debito_desvio_padrao_Mbit_s": item["throughput_std"],
                                 "jitter_medio_ms": item["jitter_mean"],
                                 "perda_media_percent": item["loss_mean"]})
    svg_path = args.output / "debito_medio.svg"
    write_svg(svg_path, summaries)
    ping_summaries = {condition: summarize_ping(all_runs[condition])
                      for condition in CONDITIONS}
    ping_csv = args.output / "latencia_rtt.csv"
    with ping_csv.open("w", newline="", encoding="utf-8") as stream:
        fields = ["condicao", "n", "rtt_medio_ms", "rtt_desvio_padrao_ms", "perda_ping_media_percent"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for condition in CONDITIONS:
            item = ping_summaries[condition]
            writer.writerow({"condicao": condition, "n": item["n"],
                             "rtt_medio_ms": item["rtt_mean"],
                             "rtt_desvio_padrao_ms": item["rtt_std"],
                             "perda_ping_media_percent": item["ping_loss_mean"]})
    ping_svg = args.output / "latencia_rtt.svg"
    write_ping_svg(ping_svg, ping_summaries)
    for condition in CONDITIONS:
        print(f"{condition}: {len(all_runs[condition])} execucao(oes) validas")
    print(f"CSV: {csv_path.resolve()}\nGrafico: {svg_path.resolve()}\n"
          f"RTT CSV: {ping_csv.resolve()}\nRTT grafico: {ping_svg.resolve()}")


if __name__ == "__main__":
    main()
