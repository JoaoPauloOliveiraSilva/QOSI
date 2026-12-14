# Guião da demonstração (5–10 minutos)

## Preparação antes da gravação

- [ ] Executar `sudo docker build -t qosi-vnf:phase1 .` na VM.
- [ ] Executar um ensaio curto baseline e outro com `--qos`; confirmar `metadados.json` com `success: true`.
- [ ] Preparar uma pasta com os resultados, `monitor_metrics.txt` e `estado_vnfs.txt`.
- [ ] Aumentar a letra do terminal e fechar notificações pessoais.
- [ ] Registar a versão do código (`git rev-parse --short HEAD`) que corresponde aos resultados.

## Sequência sugerida

| Tempo | Demonstração | Evidência a mostrar |
|---|---|---|
| 0:00–0:45 | Apresentar objetivo e topologia | Diagrama e gargalo de 10 Mbit/s |
| 0:45–1:45 | Explicar perfis de tráfego | VoIP, vídeo e Best Effort; portas, taxas e DSCP |
| 1:45–3:00 | Mostrar implementação C/P/M | `regras.nft`, `configurar.sh` e exporter |
| 3:00–4:00 | Validar a cadeia e conectividade | Saída do `--check` e caminho h1/h2/h3 até srv |
| 4:00–5:30 | Executar ou mostrar ensaios | Comandos baseline/QoS e estado de conclusão |
| 5:30–7:00 | Interpretar medições | CSV/gráfico, perdas, jitter, débitos e contadores |
| 7:00–8:00 | Fechar com limitações e conclusão | Trade-offs observados e trabalho futuro |

## Notas do apresentador

### Objetivo

[Descrever em duas ou três frases o problema de partilhar o gargalo entre classes de tráfego.]

### Resultado principal

[Preencher apenas depois das repetições finais. Indicar valores, dispersão e condições do teste.]

### Limitações

[Referir limitações observadas na VM e na instrumentação; não alegar medições não recolhidas.]

### Plano de contingência

Se a VM ou o teste falhar durante a demonstração, mostrar os dados brutos e os ficheiros de evidência de uma execução validada anteriormente; identificar claramente que são resultados dessa execução.
