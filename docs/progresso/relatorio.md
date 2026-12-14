# QoSI TP3

## Relatório de progresso - Marco 2

**Implementação e primeiros testes das funções de classificação, policiamento e monitorização**

Guilherme Gonçalves - pg57546@alunos.uminho.pt  
João Silva - pg61531@alunos.uminho.pt  
Universidade do Minho, Departamento de Informática  
4710-057 Braga, Portugal  
Repositório: [github.com/JoaoPauloOliveiraSilva/QOSI](https://github.com/JoaoPauloOliveiraSilva/QOSI)

### Resumo

Este relatório documenta a implementação até ao Marco 2 do TP3 de QoSI. O trabalho seleciona três aspetos de QoS: classificação, policiamento e monitorização. A topologia foi criada com Containernet, Docker e Open vSwitch numa VM Ubuntu. A VNF C marca três perfis no campo DSCP; a VNF P aplica policiamento por taxa com `tc`; e a VNF M captura tráfego IPv4 depois do policiador e publica contadores num endpoint HTTP compatível com o formato textual do Prometheus. A cadeia C-P-M funciona na topologia, embora a iniciação automática do monitor e a sincronização final dos ficheiros ainda estejam por concluir.

### Topologia e ambiente

Os clientes h1, h2 e h3 representam, respetivamente, VoIP, vídeo e dados Best Effort. O tráfego atravessa os switches s1/s2 e as VNFs C, P e M até ao servidor srv. O enlace entre M e s2 é o gargalo configurado de 10 Mbit/s; os restantes enlaces emulados são de 100 Mbit/s. A figura apresenta a arquitetura usada na proposta e validada na VM.

![Topologia experimental com a cadeia C-P-M](../fase1/topologia.png)

*Figura 1. Arquitetura experimental prevista e usada na cadeia de VNFs.*

O ambiente de ensaio usa Ubuntu Desktop 24.04 numa VM VirtualBox, Containernet, Open vSwitch, Docker, `iperf3`, `nftables`, `tc`, `tcpdump` e Python 3.12.3. As VNFs são contentores Docker com encaminhamento IPv4. Os testes de conectividade verificaram os percursos de ida e de retorno entre os três clientes e o servidor.

| VNF | Implementação | Estado no Marco 2 |
|---|---|---|
| C - Classificação | Regras `nftables` em `vc` | Marca UDP/5001, UDP/5002 e TCP/5201; validada com tráfego e DSCP. |
| P - Policiamento | Filtros `flower` e ação `police` em `vp` | Limites por classe aplicados e contadores `tc` observados. |
| M - Monitorização | `tcpdump` e exporter Python em `vm` | Endpoint `/metrics` ativo; a classe de vídeo foi observada num ensaio integrado. |

<div class="pagebreak"></div>

## 1. VNF C - classificação e marcação

A classificação é feita no contentor `vc`, na cadeia `forward`. As regras usam interface de entrada, protocolo e porta de destino para atribuir DSCP. O valor DSCP ocupa os seis bits mais significativos do campo ToS; por isso, as regras seguintes distinguem EF (46), AF41 (34) e Best Effort (0).

```nft
table inet Classificacao {
  chain forward {
    type filter hook forward priority mangle; policy accept;
    iifname "vc-eth0" udp dport 5001 ip dscp set 46 counter
    iifname "vc-eth0" udp dport 5002 ip dscp set 34 counter
    iifname "vc-eth0" tcp dport 5201 ip dscp set 0 counter
  }
}
```

Os perfis de tráfego correspondem a VoIP UDP na porta 5001, vídeo UDP na porta 5002 e dados TCP na porta 5201. As regras encontram-se na tabela `inet Classificacao` e estão carregadas na VNF C durante os ensaios com QoS.

## 2. VNF P - policiamento

A VNF P usa um qdisc `clsact` e filtros de ingresso na interface `vp-eth0`. O seletor `flower ip_tos .../0xfc` compara os bits DSCP sem usar os dois bits ECN. A ação `police` permite tráfego dentro do perfil e descarta excedentes. A configuração validada na VM usa os seguintes perfis:

```bash
tc qdisc add dev vp-eth0 clsact
tc filter add dev vp-eth0 ingress protocol ip pref 10 flower ip_tos 0x88/0xfc action police rate 6mbit burst 32k conform-exceed drop/ok
tc filter add dev vp-eth0 ingress protocol ip pref 20 flower ip_tos 0xb8/0xfc action police rate 500kbit burst 32k conform-exceed drop/ok
tc filter add dev vp-eth0 ingress protocol ip pref 30 flower ip_tos 0x00/0xfc action police rate 3mbit burst 32k conform-exceed drop/ok
```

| Perfil | ToS/DSCP | Débito oferecido | Limite configurado |
|---|---|---:|---:|
| Vídeo | `0x88`, DSCP 34 | 8 Mbit/s UDP | 6 Mbit/s |
| VoIP | `0xb8`, DSCP 46 | 100 kbit/s UDP | 500 kbit/s |
| Best Effort | `0x00`, DSCP 0 | TCP até saturação | 3 Mbit/s |

Num snapshot manual dos filtros `tc`, o perfil VoIP registou 783 pacotes e zero descartes; o vídeo registou 7 780 pacotes e 3 726 descartes; e Best Effort registou 1 868 pacotes e 280 descartes. Estes são contadores de uma execução, não uma média de ensaios repetidos.

![Saída do comando dump da topologia no Containernet](../evidencias/fase1/dump.png)

*Figura 2. Nós e interfaces da topologia iniciada no Containernet.*

<div class="pagebreak"></div>

## 3. VNF M - monitorização

A VNF M executa `tcpdump` na interface de entrada `vm-eth0`, depois do policiador. O exporter Python lê linhas IPv4 de `tcpdump -vv`, extrai o campo ToS e o comprimento IP, calcula `DSCP = ToS >> 2` e agrega contagens por classe. O servidor HTTP fica ativo na porta 9100 e publica `/metrics` no formato textual do Prometheus. As métricas implementadas são `qosi_monitor_capture_up`, `qosi_monitor_packets_total` e `qosi_monitor_ip_bytes_total`.

Excerto representativo do parser e do mapeamento usado:

```python
DSCP_TO_CLASS = {46: "voip", 34: "video", 0: "best_effort"}
PACKET_RE = re.compile(
    r"\bIP\s+\(tos\s+(0x[0-9a-fA-F]+),.*?\blength\s+(\d+)\)"
)

tos = int(match.group(1), 16)
ip_length = int(match.group(2))
dscp = tos >> 2
```

O endpoint foi consultado a partir da CLI do Containernet. `qosi_monitor_capture_up 1` confirmou que o exporter e o `tcpdump` estavam ativos. Durante o ensaio de vídeo UDP, foram observados os seguintes valores cumulativos:

| Classe no exporter | DSCP | Pacotes | Bytes IP |
|---|---:|---:|---:|
| Vídeo | 34 | 3 353 | 4 116 288 |
| VoIP | 46 | 0 | 0 |
| Best Effort e outro tráfego DSCP 0 | 0 | 16 | 1 331 |

No mesmo ensaio, o cliente ofereceu vídeo UDP a 8 Mbit/s durante 10 s, com payload de 1 200 bytes. O `iperf3` reportou 7,38 Mbit/s no emissor e 2,35 Mbit/s no recetor, com 4 581 datagramas perdidos em 7 817 (cerca de 59%). A diferença confirma que existe perda no percurso; estes valores não demonstram, por si só, que o limite de 6 Mbit/s foi atingido. É necessário relacioná-los com os contadores do filtro `tc` e repetir o ensaio sob condições controladas.

Os bytes do exporter são comprimentos IP indicados pelo `tcpdump`; não incluem cabeçalhos Ethernet. Os contadores são cumulativos desde o arranque do processo. O exporter responde a pedidos HTTP, mas ainda não foi ligado a uma instância Prometheus ou a um dashboard Grafana.

<div class="pagebreak"></div>

## 4. Resultados, limitações e próximos passos

Como referência da Fase 1, um ensaio baseline de 60 s sem políticas de QoS registou os resultados abaixo. A saída original está em `docs/evidencias/fase1/resultados_60s.png`. São valores de uma execução e não devem ser comparados diretamente com o teste de vídeo acima, cuja carga e duração são diferentes.

| Perfil baseline | Débito recebido | Jitter UDP | Perda UDP |
|---|---:|---:|---:|
| VoIP | 0,087 Mbit/s | 4,55 ms | 13,16% |
| Vídeo | 6,929 Mbit/s | 0,81 ms | 13,27% |
| Dados TCP | 1,812 Mbit/s | - | - |

### Avaliação do estado

O trabalho demonstra a classificação DSCP, o policiamento por taxa e a recolha de contadores numa cadeia Docker dentro de uma topologia emulada. A monitorização foi validada com uma classe de tráfego; os contadores das classes VoIP e Best Effort ainda precisam de ser medidos com fluxos dedicados através do exporter. A firewall/controlo de acesso e o agendamento de filas não foram implementados nesta versão. O âmbito escolhido cobre os três aspetos mínimos de classificação, policiamento e monitorização indicados no enunciado [1].

Há três limitações a resolver antes de fechar a entrega: (1) automatizar o arranque da VNF M com a topologia; (2) sincronizar no repositório os ficheiros efetivamente usados na VM, em especial o exporter e as três regras de policiamento; (3) repetir as experiências de forma isolada e concorrente, guardando JSON, métricas e contadores com parâmetros e duração consistentes. A elevada perda no teste de vídeo deve ser investigada, sem a apresentar como melhoria de QoS. O próximo ciclo deverá comparar baseline e QoS com pelo menos cinco repetições, recolher throughput, jitter, perda e RTT, e calcular média e dispersão.

### Referências

[1] Universidade do Minho, “TP3: Implementação de mecanismos de QoS usando VNFs,” QoSI, ano letivo 2026/2027, pp. 1-4.  
[2] Universidade do Minho, “Monitorização e Controlo de QoS via VNFs,” diapositivo 7, 2026/2027.  
[3] Containernet, “[Use Docker containers as hosts in Mininet emulations](https://containernet.github.io/).”  
[4] The nftables project, “[Quick reference: nftables in 10 minutes](https://wiki.nftables.org/wiki-nftables/index.php/Quick_reference-nftables_in_10_minutes).”  
[5] Linux manual pages, “[tc(8)](https://man7.org/linux/man-pages/man8/tc.8.html)” and “[tc-police(8)](https://www.man7.org/linux/man-pages/man8/police.8.html).”  
[6] Prometheus Authors, “[Exposition formats](https://prometheus.io/docs/instrumenting/exposition_formats/).”
