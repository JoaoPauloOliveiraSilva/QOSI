# Tutorial de QoSI da fase 1

Este guia acompanha a primeira entrega do TP3. No final terás uma rede virtual com três clientes, dois switches, três contentores preparados para alojar VNFs e um servidor. Terás também testes de conectividade, tráfego sintético e evidências para preencher a proposta de 2 a 3 páginas.

> Nota: este tutorial regista a configuração histórica da fase 1. A topologia final no código evoluiu para quatro VNFs em cadeia (C→P→F→M); usa `testes/plano_validacao_firewall.md` para as instruções e parâmetros atuais.

Nesta fase, os três contentores apenas encaminham pacotes. Classificação, policiamento e monitorização própria das VNFs serão implementados na fase 2. Os limites de capacidade dos enlaces servem para emular a rede e não equivalem a uma VNF de policiamento.

## 1 Preparar a VM

Entra no Ubuntu com `vboxuser`. Abre o Terminal com **Ctrl+Alt+T**. Todos os comandos de instalação deste guia são executados no Ubuntu, não no PowerShell do Windows. No Terminal, cola com **Ctrl+Shift+V**. Não escrevas os símbolos de prompt `$` ou `mininet>` que possas ver em exemplos.

A VM observada tem 6000 MB de RAM, 4 vCPU e disco de 25 GB. Regista estes valores reais na proposta; os 60 GB do template eram uma recomendação. A configuração gráfica foi ajustada para Xorg.

Com a VM desligada normalmente, podes criar um snapshot no VirtualBox, com o nome `Ubuntu antes do ambiente QoSI`, e voltar a iniciá-la. Não é necessário reinstalar o Ubuntu.

Confirma a ligação à Internet e o espaço disponível:

```bash
cat /etc/os-release
df -h /
getent hosts github.com
```

Deves ver Ubuntu 24.04, espaço livre e um endereço para github.com. Os downloads de ferramentas e imagens precisam de Internet. Os ensaios de tráfego ficarão na rede emulada dentro da VM.

## 2 Abrir a pasta do projeto

Os scripts de execução estão na raiz do repositório. Se já tens o projeto na VM, executa `cd ~/qosi` e continua na secção 3.

Numa instalação nova, instala Git e obtém o repositório apenas se a pasta ainda não existir:

```bash
sudo apt update
sudo apt install -y git
git clone https://github.com/JoaoPauloOliveiraSilva/QOSI.git ~/qosi
cd ~/qosi
```

A proposta está em `docs/fase1/` e as capturas ficam em `docs/evidencias/fase1/`. Os antigos pacotes de transferência ISO e ZIP foram retirados da estrutura ativa.

## 3 Instalar o ambiente

Usaremos Containernet, uma extensão do Mininet que liga contentores Docker à topologia. O script segue o instalador oficial e instala o pacote Python num ambiente virtual, conforme indicado para Ubuntu 24.04. Não precisas de instalar Mininet separadamente.

```bash
cd ~/qosi
bash instalar_ambiente.sh
```

Executa o script com o utilizador normal. Ele pedirá a palavra-passe de `sudo` quando necessário. Aguarda pela mensagem **Ambiente instalado e verificacoes basicas concluidas**. A instalação pode demorar vários minutos. Não feches o Terminal durante o processo.

O script cria:

| Caminho no Ubuntu | Conteúdo |
|---|---|
| `~/qosi` | Ficheiros do projeto |
| `~/qosi-tools/containernet` | Código do Containernet |
| `~/qosi-tools/venv` | Ambiente Python |
| `~/qosi/registos` | Versões, commit e registos de instalação |

Se o script parar, consulta o último erro e o registo em `registos/instalacao-*.log`. Não prossigas para os testes enquanto a instalação não terminar. O script preserva instalações Docker conflituantes e pede que sejam resolvidas, em vez de as remover automaticamente.

Confirma os serviços e a importação:

```bash
sudo docker version
sudo ovs-vsctl show
sudo ~/qosi-tools/venv/bin/python3 -c 'from mininet.net import Containernet; print("Containernet OK")'
```

Deve aparecer a versão de cliente e servidor Docker, a informação do Open vSwitch e `Containernet OK`.

## 4 Construir a imagem dos contentores

```bash
cd ~/qosi
sudo docker build -t qosi-vnf:phase1 .
sudo docker image inspect qosi-vnf:phase1 --format '{{.Id}}'
```

O ponto final do primeiro comando é obrigatório: indica a pasta onde está o Dockerfile. O segundo comando deve devolver o identificador da imagem. Guarda esse identificador nas notas do projeto.

## 5 Compreender a topologia

```text
h1 VoIP  ─┐
h2 Vídeo ─┼─ s1 ─ vc ─ vp ─ vm ─ s2 ─ srv
h3 Dados ─┘                10 Mbit/s ─┘
```

O gargalo de 10 Mbit/s fica na ligação **vm → s2**. Os restantes enlaces têm 100 Mbit/s. `s1` e `s2` são switches Open vSwitch. `vc`, `vp` e `vm` são routers Linux em contentores Docker com duas interfaces; destinam-se às futuras funções de classificação, policiamento e monitorização. Não existe caminho alternativo que evite os três contentores.

As filas dos enlaces são limitadas a 100 pacotes e os offloads TSO, GSO e GRO são desativados nas interfaces dos hosts e routers. Estes parâmetros fazem parte da configuração experimental e devem manter-se iguais nas comparações. Sem este controlo, a execução inicial nesta VM acumulou atrasos e os ensaios concorrentes terminaram por timeout.

| Nó | Interface | Endereço |
|---|---|---|
| h1 | h1-eth0 | 10.10.1.11/24 |
| h2 | h2-eth0 | 10.10.1.12/24 |
| h3 | h3-eth0 | 10.10.1.13/24 |
| vc | vc-eth0 / vc-eth1 | 10.10.1.1/24 / 10.10.12.1/30 |
| vp | vp-eth0 / vp-eth1 | 10.10.12.2/30 / 10.10.23.1/30 |
| vm | vm-eth0 / vm-eth1 | 10.10.23.2/30 / 10.10.4.1/24 |
| srv | srv-eth0 | 10.10.4.10/24 |

Os clientes usam vc como gateway e o servidor usa vm. O programa configura também as rotas de retorno e o encaminhamento IPv4. Não precisas de escrever rotas à mão.

## 6 Verificar a conectividade

```bash
cd ~/qosi
mkdir -p registos evidencias
set -o pipefail
sudo ~/qosi-tools/venv/bin/python3 topologia.py --check 2>&1 | tee registos/conectividade-inicial.txt
```

O programa cria a rede, testa os três clientes para o servidor e o servidor para os três clientes e desmonta a rede. Deves ver **seis linhas com OK**. Se aparecer `FALHOU`, resolve primeiro a conectividade; não interpretes medições de tráfego nessa situação.

## 7 Explorar e fotografar a topologia

```bash
sudo ~/qosi-tools/venv/bin/python3 topologia.py
```

Após os testes aparece a consola Mininet. **Só nessa consola**, escreve um comando de cada vez:

```text
nodes
net
dump
vc ip -br addr
vc ip route
vp ip route
vm ip route
h1 ping -c 3 10.10.4.10
```

`nodes` lista os nós; `net` lista as ligações; `dump` mostra interfaces e processos. Os restantes comandos mostram o endereçamento, as rotas e um teste de ida e volta. Não é esperado que estes hosts isolados tenham Internet.

Guarda capturas de `nodes` e `net`, das rotas e do ping. Usa a aplicação **Screenshot** do Ubuntu e guarda em `~/qosi/evidencias`. Um diagrama explica a arquitetura; as capturas demonstram a configuração realmente executada.

Para voltar ao Terminal normal e desmontar a rede:

```text
exit
```

Não abras uma segunda execução da topologia enquanto a primeira estiver ativa.

## 8 Gerar os três perfis de tráfego

O ensaio automático arranca três servidores iperf3 em portas diferentes e lança os clientes em concorrência:

Os clientes arrancam pela ordem VoIP, vídeo e TCP, com um segundo de intervalo entre eles para permitir a ligação inicial antes da entrada da carga seguinte. Cada fluxo mantém a duração pedida; por isso, a janela em que os três coexistem é aproximadamente dois segundos mais curta. Os instantes de arranque ficam nos metadados.

| Perfil | Origem | Tráfego de dados | Porta |
|---|---|---|---|
| VoIP sintético | h1 | UDP 100 kbit/s, datagramas de 160 bytes | 5001 |
| Vídeo sintético | h2 | UDP 8 Mbit/s, datagramas de 1200 bytes | 5002 |
| Dados Best Effort | h3 | TCP a tentar ocupar a capacidade disponível | 5201 |

Estes perfis representam características das aplicações. Não são chamadas RTP nem reprodução real de vídeo. O TCP não tem uma taxa garantida. Mesmo os testes UDP usam uma ligação TCP de controlo do iperf3.

No Terminal normal, depois de sair da consola Mininet:

```bash
cd ~/qosi
sudo ~/qosi-tools/venv/bin/python3 topologia.py --demo --duration 60 --output resultados
```

Aguarda cerca de um minuto, além do tempo de criação e limpeza da rede. Deves ver `Ensaio concluido.` e o caminho da pasta de resultados. Cada execução cria uma pasta nova, sem substituir as anteriores.

```bash
ls resultados
```

Dentro de `resultados/<data_hora>/` encontrarás os JSON dos clientes e servidores, `ping_rtt.txt`, `conectividade.txt`, `metadados.json` e ficheiros `stderr`. Os JSON só ficam completos quando o teste termina. Um ficheiro stderr vazio é normal se não existirem mensagens de erro.

Para resumir uma execução, substitui `PASTA_DA_EXECUCAO` pelo nome que apareceu:

```bash
python3 resumir_resultados.py resultados/PASTA_DA_EXECUCAO
```

O resumo usa as medições do servidor recetor. Débito recebido é apresentado em Mbit/s; jitter e perda aplicam-se a UDP. Para TCP, essas colunas ficam vazias. O RTT vem do ping e mede ida e volta. Guarda os resultados que obtiveres, mesmo que sejam diferentes do esperado; não substituas valores por exemplos.

Este é um ensaio piloto de 60 segundos sem exclusão inicial. Para a avaliação posterior poderás usar cinco repetições e um período de estabilização. Se adotares `iperf3 -t 60 -O 5`, escreve no relatório **65 segundos totais, com 60 segundos úteis**. Ajusta a frase do template para que corresponda ao procedimento realmente usado.

### Ensaio isolado opcional

Para observar só VoIP, inicia novamente a topologia interativa. Na consola Mininet executa:

```text
srv iperf3 -s -p 5001 -1 > /tmp/qosi-voip-servidor.txt 2>&1 &
h1 iperf3 -c 10.10.4.10 -p 5001 -u -b 100k -l 160 -t 20
```

O primeiro comando fica em segundo plano e termina após um teste. Repete o primeiro comando antes de cada novo cliente. Para vídeo usa porta 5002, h2, `-b 8M -l 1200`; para dados usa porta 5201, h3, retirando `-u -b ... -l ...`. Guarda a saída que quiseres comparar com o ensaio concorrente. Termina a topologia com `exit`.

## 9 Guardar o trabalho em Git

No Terminal normal:

```bash
cd ~/qosi
git init
git status
```

Se ainda não definiste a identidade Git, substitui os valores seguintes pelos teus:

```bash
git config user.name "O teu nome"
git config user.email "O teu email academico"
git add .
git commit -m "Preparar topologia e ensaios piloto da fase 1"
```

Os registos e resultados iniciais ficam versionados com os scripts. Para trabalho de grupo, cada pessoa deve usar a sua identidade. Criar um repositório local não publica os ficheiros; a publicação num GitHub/GitLab fica para quando definires esse repositório.

## 10 Preencher a proposta

Abre o Word em docs/fase1/Proposta_QoSI.docx no Windows. Preenche nomes, números, turma, datas e URL do Git quando existir. Corrige a memória/disco para os valores efetivos da VM e usa o plano de endereçamento deste tutorial nas tuas notas.

A proposta mantém **2 a 3 páginas**, incluindo diagrama, aspetos selecionados, ferramentas e Gantt. Indica o estado real: topologia encaminhada e tráfego piloto testados, com funções QoS planeadas para a fase 2. Inclui uma referência curta às evidências no repositório; não precisas de transformar a proposta numa coleção de capturas de ecrã.

Revê as datas do Gantt e os responsáveis. O cronograma ajustado dos slides indica proposta no fim da semana 3, enquanto o texto inicial menciona semana 2. Usa a data publicada pela UC. Exporta a proposta preenchida para PDF e confirma o número de páginas antes de entregar.

## 11 O que vem a seguir

Na fase 2, `vc` passará a classificar e marcar DSCP; `vp` aplicará `tc police` com parâmetros de taxa e burst; `vm` recolherá métricas por classe e agregará os dados dos ensaios. DSCP por si só não atribui prioridade e uma fila HTB/TBF de shaping não é equivalente ao policiamento por descarte.

Nas fases 3 e 4, compararás a mesma topologia e cargas sem e com essas políticas, repetindo experiências, analisando resultados e ajustando parâmetros. Não concluas que a QoS melhorou a partir do piloto desta fase: ainda não existe essa comparação.

## Resolução de problemas

| Sintoma | Ação |
|---|---|
| `ModuleNotFoundError: mininet` | Usa o Python completo `~/qosi-tools/venv/bin/python3`, também com sudo. |
| Docker permission denied | Usa `sudo docker ...`; não é necessário alterar grupos neste tutorial. |
| Imagem qosi-vnf indisponível | Executa o docker build dentro de `~/qosi`. |
| A instalação falhou | Consulta `registos/instalacao-*.log`; não avances até resolver o erro. |
| Ficaram interfaces após uma interrupção | Confirma que nenhuma experiência está ativa e usa `sudo ~/qosi-tools/venv/bin/mn -c`. A limpeza pode terminar outras redes Mininet desta VM. |
| Não funciona colar texto | No Terminal Ubuntu é Ctrl+Shift+V. A área de transferência Windows/VM depende de configuração adicional; o CD virtual evita essa dependência para os ficheiros. |
| Aviso `sch_htb: quantum ... is big` | É um aviso do HTB que o Mininet pode apresentar com o prefixo Error. Verifica a conclusão do ensaio e os JSON; esse aviso, isoladamente, não significa que o teste falhou. |
| Ecrã de login voltou a ficar preto | Ctrl direito+F3 abre uma consola no VirtualBox. Preserva a configuração Xorg já aplicada e recolhe o erro antes de alterar opções. |

## Fontes

- Enunciado local QoSI_TP3.pdf, páginas 2 a 4; apresentação local, diapositivo 7.
- [Containernet instalação e utilização](https://github.com/containernet/containernet).
- [Playbook oficial de instalação](https://github.com/containernet/containernet/blob/master/ansible/install.yml).
- [Manual do iperf3](https://software.es.net/iperf/invoking.html).
- [FAQ do iperf3](https://software.es.net/iperf/faq.html).
- [Mininet walkthrough](https://mininet.org/walkthrough/).

Os ficheiros foram verificados estaticamente e a topologia foi executada nesta VM. Durante o diagnóstico, o ensaio concorrente inicial falhou; após limitar as filas, desativar offloads e espaçar o arranque dos clientes, os testes dos três fluxos com 10 e 60 segundos terminaram com sucesso. O resumo CSV do ensaio de 60 segundos foi também gerado e verificado. Preserva a configuração e verifica a conclusão e os JSON em cada nova execução.
