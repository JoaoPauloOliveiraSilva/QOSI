# QoSI TP3

Universidade do Minho, Departamento de Informática, 2026/2027.

Guilherme Gonçalves — pg57546@alunos.uminho.pt

João Silva — pg61531@alunos.uminho.pt

Repository: https://github.com/JoaoPauloOliveiraSilva/QOSI

Phase 1 contains the working topology, connectivity checks and synthetic traffic experiments. The VNF policies for the next phase have not been implemented. All future implementation files listed below are intentionally empty.

## Current files

| Path | Purpose |
|---|---|
| `topologia.py` | Working phase 1 topology and traffic tests |
| `resumir_resultados.py` | Receiver metrics and CSV summary |
| `Dockerfile` | Shared image for the three VNF containers |
| `instalar_ambiente.sh` | Ubuntu environment installation |
| `docs/enunciados/` | Original assignment PDFs |
| `docs/fase1/` | Proposal, tutorial and topology diagram |
| `docs/evidencias/fase1/` | Screenshots and evidence |
| `resultados/` | Experiment output; keep raw JSON and metadata |

## Next work

| Empty file | Work to implement |
|---|---|
| `vnfs/classificacao/regras.nft` | Traffic identification and DSCP marking |
| `vnfs/policiamento/configurar.sh` | Per-class tc policing |
| `vnfs/monitorizacao/exporter.py` | Per-class monitoring and metrics export |
| `integracao/cadeia_vnfs.py` | Apply the VNF policies to the existing topology |
| `testes/cenarios.py` | Repeatable baseline and QoS experiments |
| `analise/comparar_resultados.py` | Compare metrics and produce figures |
| `docs/progresso/relatorio.md` | Progress report |
| `docs/final/relatorio.md` | Final report |
| `docs/final/demonstracao.md` | Demonstration script |

## Run phase 1 inside the Ubuntu VM

```bash
cd ~/qosi
sudo docker build -t qosi-vnf:phase1 .
sudo ~/qosi-tools/venv/bin/python3 topologia.py --check
sudo ~/qosi-tools/venv/bin/python3 topologia.py --demo --duration 60 --output resultados
python3 resumir_resultados.py resultados/PASTA_DA_EXECUCAO
```

Read [the tutorial](docs/fase1/tutorial.md) for the full procedure. Do not run the empty future-phase files yet.

Old duplicate files, transfer ISO/ZIP packages and temporary tooling are kept only in `.archive/`, which is excluded from Git. Existing experimental measurements must not be replaced with example values.
