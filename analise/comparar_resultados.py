#!/usr/bin/env python3
"""Resume repeticoes validas de baseline/QoS e gera um SVG de debito."""

import argparse
import csv
import json
from pathlib import Path
import statistics


PROFILES = ("voip", "video", "dados")
CONDITIONS = ("baseline", "qos")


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
    for condition in CONDITIONS:
        print(f"{condition}: {len(all_runs[condition])} execucao(oes) validas")
    print(f"CSV: {csv_path.resolve()}\nGrafico: {svg_path.resolve()}")


if __name__ == "__main__":
    main()
