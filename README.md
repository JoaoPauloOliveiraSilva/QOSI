# QoSI TP3

Universidade do Minho, Departamento de Informática, 2026/2027.

Guilherme Gonçalves — pg57546@alunos.uminho.pt

João Silva — pg61531@alunos.uminho.pt

Repository: https://github.com/JoaoPauloOliveiraSilva/QOSI

The repository contains a Containernet topology with classification, policing, firewall and monitoring VNFs. The classifier marks VoIP, video and Best Effort traffic with DSCP; the policer applies per-class `tc police` rules; the firewall permits the project's test flows and blocks other forwarded traffic; and the monitor exports packet and IP-byte counters at `/metrics`. Baseline and QoS conditions both include the same firewall so the QoS comparison remains controlled. The emulated bottleneck is 10 Mbit/s; the other links are 20 Mbit/s to keep them above the bottleneck without oversized HTB quanta. The current policer limits, matching the VM configuration, are EF/VoIP 500 kbit/s, AF41/video 7 Mbit/s, and Best Effort 2 Mbit/s. Measurements are preliminary and require repeatable comparison and analysis.

## Current files

| Path | Purpose |
|---|---|
| `topologia.py` | Topology, connectivity checks and traffic experiments |
| `resumir_resultados.py` | Receiver metrics and CSV summary |
| `Dockerfile` | Shared image for the VNF containers |
| `vnfs/firewall/regras.nft` | Firewall whitelist for ICMP and the VoIP, video and data test ports |
| `instalar_ambiente.sh` | Ubuntu environment installation |
| `docs/enunciados/` | Original assignment PDFs |
| `docs/fase1/` | Proposal, tutorial and topology diagram |
| `docs/evidencias/fase1/` | Screenshots and evidence |
| `resultados/` | Experiment output; keep raw JSON and metadata |

## Next work

| Path | Current role / remaining work |
|---|---|
| `vnfs/classificacao/regras.nft` | DSCP classification rules; verify counters for each profile |
| `vnfs/policiamento/configurar.sh` | Per-class `tc police` rules; validate limits under controlled load |
| `vnfs/monitorizacao/exporter.py` | Per-class packet and IP-byte metrics at `/metrics` |
| `integracao/cadeia_vnfs.py` | Configure C/P/F, start/stop the monitor and collect VNF state |
| `testes/cenarios.py` | Run repeated baseline and QoS experiments |
| `analise/comparar_resultados.py` | Aggregate valid runs into CSV and SVG |
| `docs/progresso/relatorio.md` | Progress report source |
| `docs/final/relatorio.md` | Final report after experiments |
| `docs/final/demonstracao.md` | Demonstration script |

## Build and run inside the Ubuntu VM

```bash
cd ~/qosi
sudo docker build -t qosi-vnf:phase1 .
sudo ~/qosi-tools/venv/bin/python3 topologia.py --check
sudo ~/qosi-tools/venv/bin/python3 topologia.py --demo --duration 60 --output resultados/baseline
python3 resumir_resultados.py resultados/PASTA_DA_EXECUCAO
```

The topology inserts `vf` between the policer and monitor: `h1/h2/h3 -> vc -> vp -> vf -> vm -> srv`. Both baseline and QoS load the firewall. `--check` also tests that TCP/5003 is blocked while the other endpoint is listening. The demo starts the monitor inside `vm`, runs concurrent VoIP/video/data traffic, then saves raw iperf JSON, `monitor_metrics.txt`, firewall counters, metadata and VNF state in a timestamped folder. Run an equivalent QoS test with:

```bash
sudo ~/qosi-tools/venv/bin/python3 topologia.py --demo --qos --duration 60 --output resultados/qos
```

For five runs of each condition, followed by automatic per-run summaries. Use a fresh output folder so results from older rate configurations are not mixed:

```bash
sudo ~/qosi-tools/venv/bin/python3 testes/cenarios.py --repetitions 5 --duration 60 --output resultados/relatorio/final_7m_500k_2m
python3 analise/comparar_resultados.py resultados/relatorio/final_7m_500k_2m/baseline resultados/relatorio/final_7m_500k_2m/qos --output resultados/relatorio/final_7m_500k_2m/analise
```

This is a long experiment: ten runs, with three simultaneous flows per run. Start with `--repetitions 1 --duration 10` as a short pilot. Check each run's `metadados.json` and stderr files before interpreting the aggregate. The comparison script excludes runs marked unsuccessful and writes throughput and RTT CSV/SVG summaries. The RTT is the h1-to-server ping round trip under the concurrent load, not a per-application one-way delay. It reports the measurements; it does not claim statistical significance.

The interactive topology also starts the monitor after the connectivity checks. To inspect it, enter the Mininet CLI and run `vm python3 -c "from urllib.request import urlopen; print(urlopen('http://127.0.0.1:9100/metrics').read().decode())"`.

Read [the tutorial](docs/fase1/tutorial.md) for the environment and topology setup. See [the final report outline](docs/final/relatorio.md) and [demo outline](docs/final/demonstracao.md) for the remaining deliverables. The experiment results must be collected in the VM; never replace missing measurements with example values.

See [the validation plan](testes/plano_validacao_firewall.md) for the complete VNF test matrix, experiment runs and evidence checklist for the final report.

Old duplicate files, transfer ISO/ZIP packages and temporary tooling are kept only in `.archive/`, which is excluded from Git. Existing experimental measurements must not be replaced with example values.
