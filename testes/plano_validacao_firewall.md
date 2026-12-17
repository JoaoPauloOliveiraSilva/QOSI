# Plano de validação e recolha de evidências para o relatório final

Este plano orienta os testes finais do projeto QoSI na VM Ubuntu com Containernet. A cadeia atual é `h1/h2/h3 -> vc (classificação) -> vp (policiamento) -> vf (firewall) -> vm (monitorização) -> srv`. O relatório deve descrever resultados medidos na VM, guardar os dados brutos e explicar limitações e configurações. O gargalo é 10 Mbit/s e os restantes enlaces são 20 Mbit/s. Não executar tráfego fora da topologia isolada do projeto.

O plano cobre os quatro aspetos implementados: classificação, policiamento, firewall/controlo de acesso e monitorização. O agendamento de filas não está implementado; não o apresentar como trabalho feito. O requisito mínimo do enunciado inclui C, P e M; F é uma extensão escolhida.

## 0. Antes de começar

Na VM, atualizar a branch e reconstruir a imagem porque a firewall foi acrescentada ao Dockerfile:

```bash
cd ~/qosi
git pull --ff-only main master
git rev-parse --short HEAD
sudo docker build -t qosi-vnf:phase1 .
```

Registar no relatório/evidências:

- Hash do commit usado nos testes.
- Versão Ubuntu/kernel, Docker, Containernet, Open vSwitch, Python e iperf3.
- CPU e RAM atribuídas à VM (`nproc`, `free -h`).
- Taxas atualmente configuradas em `vnfs/policiamento/configurar.sh`: VoIP/EF 500 kbit/s, vídeo/AF41 7 Mbit/s e Best Effort 2 Mbit/s; duração, tamanho da carga e gargalo de 10 Mbit/s.
- Se outro ensaio estiver a decorrer, pará-lo antes de iniciar uma nova topologia.

Verificar os comandos e ferramentas disponíveis:

```bash
sudo docker image inspect qosi-vnf:phase1
sudo ovs-vsctl show
```

## 1. Topologia, encaminhamento e teste negativo da firewall

Executar o teste funcional automático:

```bash
sudo ~/qosi-tools/venv/bin/python3 topologia.py --check
```

Critérios de aprovação:

- Os seis pings entre cada cliente (`h1`, `h2`, `h3`) e `srv` passam nos dois sentidos.
- A sonda TCP/5003 apresenta `Firewall TCP/5003: BLOQUEADO (OK)`. O programa inicia um servidor temporário nessa porta antes da tentativa.
- Não há traceback nem erro de criação de interfaces/contentores.
- Guardar a saída integral como evidência.

Para inspecionar regras e contadores dentro da VNF, arrancar a CLI interativa:

```bash
sudo ~/qosi-tools/venv/bin/python3 topologia.py
```

Na CLI `containernet>`:

```text
nodes
net
dump
vf ip route
vf nft list table inet Firewall
```

Confirmar a cadeia C→P→F→M e as redes/endereço esperados. A política da firewall deve ser `drop`; as portas autorizadas devem corresponder às utilizadas pelo projeto. Sair com `exit`.

## 2. Testes isolados das VNFs com carga controlada

Cada teste abaixo arranca uma topologia nova. Assim, os contadores começam limpos. A firewall e o monitor arrancam por omissão; instalar manualmente apenas a VNF que se quer testar, salvo quando a classificação é necessária para produzir DSCP.

### 2.1 Classificação C

1. Arrancar `topologia.py` sem `--qos` e, na CLI, instalar apenas o classificador:

```text
vc nft -f /etc/qosi/classificacao.nft
```

2. Na CLI `containernet>`, iniciar uma captura limitada em background:

```text
vp tcpdump -ni vp-eth0 -vv -c 10 'udp dst port 5001' >/tmp/c-voip.txt 2>&1 &
```

3. Na CLI, iniciar o servidor e o fluxo VoIP de teste:

```text
srv iperf3 -s -1 -p 5001 >/tmp/c-servidor.log 2>&1 &
h1 iperf3 -c 10.10.4.10 -p 5001 -u -b 100k -l 160 -t 10
```

Depois do cliente terminar, ler a captura com `vp cat /tmp/c-voip.txt`. Repetir para vídeo (cliente `h2`, porta 5002, `-u -b 8M -l 1200 -t 10`) e dados (cliente `h3`, porta 5201, `-t 10`). Reiniciar o servidor iperf3 na porta correspondente antes de cada fluxo.

Critérios/evidências: `vc nft list table inet Classificacao` mostra os contadores a subir; a captura a jusante mostra DSCP/TOS EF `0xb8` em UDP/5001, AF41 `0x88` em UDP/5002 e Best Effort `0x00` em TCP/5201. Guardar a saída das regras e as capturas.

### 2.2 Policiamento P

Arrancar uma topologia nova sem `--qos`, instalar apenas a configuração de policiamento e conferir a regra antes de gerar carga:

```text
vp bash /etc/qosi/configurar-policia.sh
vp tc -s filter show dev vp-eth0 ingress
```

Para isolar P, enviar pacotes já marcados com `iperf3 -S` (TOS): VoIP `0xb8`, vídeo `0x88`, Best Effort `0x00`; não carregar as regras de C nesta execução. Oferecer a cada classe uma taxa superior ao limite que está atualmente no script. Para UDP, por exemplo, usar `-u -b <taxa-acima-do-limite> -t 20`; para dados TCP usar um servidor na porta 5201 e cliente `-t 20 -S 0x00`.

Critérios/evidências:

- As três regras `tc` correspondem aos DSCP/limites definidos no script.
- Após tráfego acima do limite, o contador `dropped`/`overlimits` da classe testada aumenta; a taxa recebida fica limitada (considerando burst e tolerância de medição).
- Guardar antes/depois de `tc -s filter show dev vp-eth0 ingress`, a taxa oferecida e a saída do iperf3.
- Não concluir que P falhou apenas porque um teste abaixo do limite não teve perdas.

### 2.3 Firewall F / controlo de acesso

Com uma topologia nova sem `--qos`, a firewall deve ser a única política de encaminhamento adicional. Confirmar:

- Tráfego legítimo ICMP entre clientes e servidor passa.
- UDP/5001 e UDP/5002 e TCP/5201 passam durante tráfego de teste; também passam as ligações TCP de controlo do iperf3 nas portas autorizadas.
- TCP/5003 falha enquanto o servidor temporário está efetivamente a escutar; usar o resultado automático do `--check` como prova.
- `vf nft list table inet Firewall` mostra contadores nas regras `accept` e no `drop` final.

Guardar regras, contadores antes/depois, saída do `--check` e uma execução com tráfego permitido. Não usar serviços ou redes reais para o teste negativo.

### 2.4 Monitorização M

Arrancar a topologia sem `--qos`; o exporter inicia automaticamente em `vm`. Consultar métricas antes e depois de gerar **um só perfil** de tráfego:

```text
vm python3 -c "from urllib.request import urlopen; print(urlopen('http://127.0.0.1:9100/metrics').read().decode())"
```

Critérios/evidências:

- `qosi_monitor_capture_up 1` confirma captura ativa.
- Ao enviar um perfil, aumenta o contador de pacotes/bytes correspondente (`voip`, `video` ou `best_effort`).
- Guardar ambos os snapshots e relacionar o incremento com o fluxo enviado.
- Não tratar o contador de bytes IP como bytes Ethernet nem a captura como medição de latência unidirecional.

## 3. Testes integrados e de carga variável

Os ensaios abaixo comparam baseline e QoS com a mesma firewall, topologia, fontes, destinos, duração e gargalo. Baseline significa classificador/policers C/P desligados; F e M continuam ativos. QoS significa C/P ativos. A oferta de vídeo e TCP saturado em conjunto deve pressionar o gargalo de 10 Mbit/s; usar VoIP isolado ou vídeo sem TCP como carga mais baixa.

### 3.1 Pilotos antes da campanha

```bash
sudo ~/qosi-tools/venv/bin/python3 topologia.py --demo --duration 10 --output resultados/relatorio/piloto/baseline
sudo ~/qosi-tools/venv/bin/python3 topologia.py --demo --qos --duration 10 --output resultados/relatorio/piloto/qos
```

Só avançar se os dois `metadados.json` indicarem `success: true`, os seis JSON de cliente/servidor forem válidos e existirem `monitor_metrics.txt`, `estado_vnfs.txt` e `conectividade.txt`. Verificar os ficheiros `*.stderr.txt`; não apagar execuções falhadas, marcar a causa e mantê-las fora da análise.

### 3.2 Campanha principal repetível

Executar cinco repetições de 60 segundos de cada condição. O enunciado não fixa um número; usamos cinco porque o relatório do Marco 2 já identificava esse valor como próximo passo. O script alterna a ordem entre repetições e cria resumos por execução. Começar numa pasta nova para não misturar medições de configurações anteriores:

```bash
sudo ~/qosi-tools/venv/bin/python3 testes/cenarios.py --repetitions 5 --duration 60 --output resultados/relatorio/final_7m_500k_2m
python3 analise/comparar_resultados.py resultados/relatorio/final_7m_500k_2m/baseline resultados/relatorio/final_7m_500k_2m/qos --output resultados/relatorio/final_7m_500k_2m/analise
```

Conferir manualmente que há cinco execuções válidas por condição. Para cada execução preservar `metadados.json`, os JSON iperf3, `resumo.csv`, `ping_rtt.txt`, `monitor_metrics.txt`, `estado_vnfs.txt`, `conectividade.txt` e erros stderr. A análise cria `comparacao.csv` e `debito_medio.svg`; também gera `latencia_rtt.csv` e `latencia_rtt.svg` a partir do resumo do ping h1→servidor. O RTT é uma medida de ida e volta sob a carga concorrente, não é latência unidirecional nem latência individual de cada aplicação.

Relatar por perfil e condição o número de execuções válidas, débito médio e desvio-padrão, perda UDP, jitter UDP e débito TCP. O gráfico gerado mostra débito, não substitui tabelas/gráficos de perda, jitter e RTT; criar gráficos adicionais a partir dos CSV se forem necessários. Cinco execuções dão uma descrição mais estável, mas não justificam alegações de significância estatística.

### 3.3 Combinações de tráfego

O ensaio integrado acima combina os três fluxos. Para demonstrar resposta a carga variável, repetir o teste controlado com estas cargas, primeiro em baseline e depois com QoS:

| Caso | Fluxos ativos | O que comparar |
|---|---|---|
| Carga baixa | VoIP apenas | Jitter/perda do fluxo sensível sem saturação concorrente |
| Carga média | VoIP + vídeo | Efeito de tráfego multimédia concorrente |
| Carga alta | VoIP + vídeo + dados TCP saturados | Congestionamento no gargalo de 10 Mbit/s e trade-off entre classes |

Em cada caso, usar a mesma duração e taxas nos dois modos; fazer pelo menos três repetições para os casos que forem usados como resultado quantitativo no relatório. Para carga baixa/média, arrancar uma topologia nova em cada condição (sem `--qos` para baseline, com `--qos` para QoS) e, na CLI, lançar servidores/clientes apenas para os perfis da linha. Exemplo de VoIP+vídeo durante 60 segundos; lançar primeiro os servidores e depois ambos os clientes em background:

```text
srv iperf3 -s -1 -p 5001 -J >/tmp/srv-voip.json 2>&1 &
srv iperf3 -s -1 -p 5002 -J >/tmp/srv-video.json 2>&1 &
h1 iperf3 -c 10.10.4.10 -p 5001 -u -b 100k -l 160 -t 60 -J --get-server-output >/tmp/voip.json 2>/tmp/voip.stderr &
h2 iperf3 -c 10.10.4.10 -p 5002 -u -b 8M -l 1200 -t 60 -J --get-server-output >/tmp/video.json 2>/tmp/video.stderr &
sh sleep 65
```

Para VoIP apenas, iniciar só o servidor/cliente VoIP. Para a carga alta, usar o `--demo` da campanha (inicia os três perfis concorrentes e guarda JSON e metadados automaticamente). Depois de `sh sleep 65` terminar, sair da CLI e copiar os JSON/logs de `/tmp` para uma pasta única daquela execução antes de iniciar outra, porque os nomes de exemplo são reutilizados. Para a campanha completa automatizada e comparações, usar `testes/cenarios.py` na secção 3.2. Não misturar experiências de durações diferentes na mesma média.

Registo mínimo a preencher (copiar uma linha por execução):

| Commit | Condição | Caso/carga | Repetição | Duração | Caminho dos dados | Válida? / motivo |
|---|---|---|---:|---:|---|---|
| | baseline/QoS | baixa/média/alta | | | | |

### 3.4 Otimização dos parâmetros

Para cumprir a otimização da Fase 3, selecionar uma classe e alterar **um limite de cada vez** em `vnfs/policiamento/configurar.sh`. Guardar a configuração/commit e executar o mesmo caso de carga antes e depois (três repetições por configuração, se os dados forem usados quantitativamente). Comparar o ganho de uma classe com perdas/jitter/débito das restantes e explicar o compromisso. Reverter ou identificar claramente a configuração final; não misturar resultados de parâmetros diferentes.

### 3.5 Custo de execução e limite da comparação

Durante um piloto de carga baixa e um de carga alta, abrir uma segunda janela da VM e recolher:

```bash
sudo docker stats --no-stream
```

Registar CPU e memória dos contentores `mn.vc`, `mn.vp`, `mn.vf` e `mn.vm` com condição e carga. Estes dados ajudam a discutir custo/escala da cadeia virtualizada. Baseline e QoS continuam ambos a usar contentores; esta experiência **não** compara diretamente VNFs com routers físicos/não virtualizados. No relatório, explicar essa limitação e não fazer essa alegação sem uma experiência adicional comparável.

## 4. Inventário de evidências para o relatório

Antes de fechar, confirmar que a pasta de evidências tem:

- Diagrama da cadeia e tabela de endereçamento atualizados; captura do `--check` aprovado.
- Excerto/configuração de cada VNF e teste isolado correspondente: DSCP/counters C, `tc` counters P, accept/drop F e métricas M.
- Dados brutos e metadados de cada execução, incluindo as falhas identificadas.
- CSV comparativo e gráficos quantitativos de débito, RTT, jitter e perdas por perfil/carga; unidades, condições e tamanho da amostra em cada legenda/tabela.
- Descrição do gargalo, taxa oferecida, taxas de policiamento, ambiente/versões e método de repetição.
- Medidas de carga/recursos da VM em carga baixa/alta (`docker stats --no-stream`, CPU/RAM) para discutir custo e escala; identificar explicitamente que baseline e QoS são ambos virtualizados e não representam uma comparação direta com hardware não virtualizado.
- Registo de contribuições do grupo no Git e hash do código associado aos resultados.
- No vídeo final (5–10 min), demonstrar topologia, cadeia, uma regra VNF, resultado funcional e gráfico principal; verificar que o link do vídeo fica no relatório.

O relatório final pedido é PDF de 10–15 páginas, com introdução, metodologia, resultados, discussão, conclusão e referências. As evidências devem permitir reproduzir os comandos e ligar cada conclusão aos dados brutos. A checklist não substitui a leitura integral do enunciado.
