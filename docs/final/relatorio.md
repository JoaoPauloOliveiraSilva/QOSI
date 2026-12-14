# QoSI TP3 — Relatório final

> Esqueleto de escrita. Substituir os campos entre parênteses retos por resultados observados e referências verificáveis. Não apresentar valores piloto como resultados finais.

## Identificação

Guilherme Gonçalves — pg57546@alunos.uminho.pt

João Silva — pg61531@alunos.uminho.pt

Universidade do Minho, Departamento de Informática, 4710-057 Braga, Portugal

Repositório: https://github.com/JoaoPauloOliveiraSilva/QOSI

## Resumo

[Problema, objetivo, topologia, VNFs implementadas, método experimental e principais resultados quantitativos.]

## 1. Introdução e objetivos

[Contexto de QoS, questão experimental e critérios de sucesso.]

## 2. Arquitetura e ambiente

### 2.1 Topologia e cadeia de serviço

Descrever e ilustrar a cadeia atual `h1/h2/h3 -> vc (classificação) -> vp (policiamento) -> vf (firewall) -> vm (monitorização) -> srv`; atualizar endereços/interfaces, gargalo, versões e recursos da VM. Indicar que a mesma firewall fica ativa em baseline e QoS.

### 2.2 Perfis de tráfego

| Classe | Protocolo e seletor | DSCP | Carga oferecida |
|---|---|---:|---:|
| VoIP | UDP/5001 | EF (46) | 100 kbit/s |
| Vídeo | UDP/5002 | AF41 (34) | 8 Mbit/s |
| Best Effort | TCP/5201 | 0 | saturação |

## 3. Implementação das VNFs

### 3.1 Classificação (C)

[Regra, ponto da cadeia, como foram verificados DSCP e contadores.]

### 3.2 Policiamento (P)

[Taxas configuradas, burst, conform-exceed, interpretação dos contadores e decisões de configuração.]

### 3.3 Monitorização (M)

[Ponto de captura, parser tcpdump, métricas exportadas, limitações de contagem e endpoint.]

### 3.4 Firewall (F)

[Whitelist de ICMP e portas de teste, política por omissão, estado conntrack, validação de portas permitidas e bloqueadas, contadores nftables.]

### 3.4 Integração e reprodutibilidade

[Arranque, scripts, versões, comando completo, recolha de logs, casos falhados e como repetir.]

## 4. Metodologia experimental

[Baseline e QoS com as mesmas cargas, duração e condições; número de repetições; ordem; métricas; gargalo; tratamento de falhas; limitações da medição.]

## 5. Resultados

### 5.1 Validação funcional por VNF

[Evidências de nftables da classificação e firewall, tc, exporter/metrics, conectividade e teste negativo TCP/5003. Incluir capturas legíveis.]

### 5.2 Comparação baseline versus QoS

[Inserir comparacao.csv e gráficos gerados. Reportar média, dispersão, perda UDP, jitter e débito TCP para cada repetição/classe.]

### 5.3 Efeito de carga e congestionamento

[Resultados com fluxos concorrentes e alterações ao policiamento; explicar trade-offs observados.]

## 6. Discussão

[Interpretar resultados, relacionar com a configuração, apontar resultados inesperados e distinguir correlação de causalidade.]

## 7. Limitações e trabalho futuro

[Ambiente virtualizado, dimensão da amostra, captura e métricas ausentes, variabilidade e melhorias.]

## 8. Conclusão

[Responder à questão experimental com base nos resultados obtidos.]

## Referências

[Documentação das ferramentas, especificações e fontes citadas no texto.]

## Apêndice A — Execução e configuração

[Comandos, versões, configuração completa e caminho para dados brutos no repositório.]

## Apêndice B — Evidências adicionais

[Saídas completas e capturas suplementares.]
