# Plano de validação da VNF de firewall

Este plano destina-se a ser executado na VM Ubuntu com Containernet. A firewall é instalada em `vf`, entre `vp` e `vm`, tanto no baseline como no ensaio QoS. O teste negativo usa apenas a rede isolada da topologia.

## 1. Atualizar e reconstruir

```bash
cd ~/qosi
git pull --ff-only main master
sudo docker build -t qosi-vnf:phase1 .
```

O rebuild é obrigatório porque o Dockerfile copia `vnfs/firewall/regras.nft` para a imagem.

## 2. Verificar topologia e ACL

```bash
sudo ~/qosi-tools/venv/bin/python3 topologia.py --check
```

Esperado: os seis pings entre `h1`/`h2`/`h3` e `srv` passam; a linha `Firewall TCP/5003: BLOQUEADO (OK)` aparece; o comando termina sem traceback. A porta 5003 tem um servidor de teste ativo durante a sonda, para que o bloqueio seja atribuído à regra.

## 3. Inspecionar regras e contadores

Durante uma execução interativa, consultar a VNF F na CLI:

```text
vf nft list table inet Firewall
```

Confirmar política `drop`, regras de aceitação para UDP/5001 e UDP/5002, TCP/5001, TCP/5002 e TCP/5201, e os contadores. A porta TCP/5003 não deve ter regra de aceitação.

## 4. Gerar tráfego permitido

Executar uma experiência curta em cada condição:

```bash
sudo ~/qosi-tools/venv/bin/python3 topologia.py --demo --duration 10 --output resultados/firewall-baseline
sudo ~/qosi-tools/venv/bin/python3 topologia.py --demo --qos --duration 10 --output resultados/firewall-qos
```

Em ambas as pastas, verificar `metadados.json` (`success: true`), os três JSON cliente/servidor, `monitor_metrics.txt` e `estado_vnfs.txt`. Em `estado_vnfs.txt`, confirmar que os contadores de aceitação de tráfego da firewall aumentaram. A conectividade de ICMP e as sessões iperf3 devem funcionar nas duas condições.

## 5. Testar negação e contadores

O `--check` executa a sonda TCP/5003 automaticamente. Repetir e guardar a saída como evidência. Na execução de demonstração, `conectividade.txt` deve conter a linha TCP/5003 com `exit=0` e `BLOCKED`; o estado nftables deve mostrar contador na regra final `drop`.

## 6. Repetições e comparação

Depois de os pilotos passarem, executar ensaios comparáveis com e sem QoS, mantendo a firewall ativa em ambos:

```bash
sudo ~/qosi-tools/venv/bin/python3 testes/cenarios.py --repetitions 3 --duration 60 --output resultados/firewall-marco
python3 analise/comparar_resultados.py resultados/firewall-marco/baseline resultados/firewall-marco/qos --output resultados/firewall-marco/analise
```

Confirmar que cada condição tem três execuções válidas e preservar a saída bruta e os contadores. Não interpretar diferenças de QoS como efeito da firewall: a firewall é igual nas duas condições.

## Evidências a entregar ao responsável pelo relatório

- Saída completa de `topologia.py --check`.
- Regras e contadores de `vf nft list table inet Firewall`.
- `metadados.json`, `estado_vnfs.txt`, `conectividade.txt` e resumos CSV dos pilotos.
- Comparação baseline/QoS e observações sobre resultados inesperados.
