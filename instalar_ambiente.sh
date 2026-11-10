#!/usr/bin/env bash
# Executar dentro do Ubuntu da VM: bash instalar_ambiente.sh
# Segue o instalador oficial do Containernet; nao instala a topologia.
set -Eeuo pipefail

if (( EUID == 0 )); then
    printf 'Executa este ficheiro com o teu utilizador normal, sem sudo.\n' >&2
    printf 'O script pede sudo apenas nos passos de sistema.\n' >&2
    exit 1
fi

if [[ ! -r /etc/os-release ]]; then
    printf 'Este instalador destina-se ao Ubuntu 24.04 da VM.\n' >&2
    exit 1
fi
# shellcheck source=/dev/null
source /etc/os-release
if [[ ${ID:-} != ubuntu || ${VERSION_ID:-} != 24.04 ]]; then
    printf 'Versao detetada: %s. Este tutorial foi preparado para Ubuntu 24.04.\n' \
        "${PRETTY_NAME:-desconhecida}" >&2
    exit 1
fi

qosi_tools_dir="${HOME}/qosi-tools"
qosi_checkout_dir="${qosi_tools_dir}/containernet"
qosi_venv_dir="${qosi_tools_dir}/venv"
qosi_project_dir="${HOME}/qosi"
qosi_logs_dir="${qosi_project_dir}/registos"
qosi_state_dir="${qosi_tools_dir}/estado"
mkdir -p "${qosi_tools_dir}" "${qosi_logs_dir}" "${qosi_state_dir}"
qosi_run_id="$(date -u +%Y%m%dT%H%M%SZ)"
qosi_log_file="${qosi_logs_dir}/instalacao-${qosi_run_id}.log"
exec > >(tee -a "${qosi_log_file}") 2>&1
trap 'printf "\nA instalacao parou na linha %s. Consulta %s antes de repetir.\n" "$LINENO" "${qosi_log_file}" >&2' ERR

printf 'Preparar ambiente QoSI em %s\n' "${PRETTY_NAME}"
printf 'Registo: %s\n' "${qosi_log_file}"

# O playbook oficial instala Docker CE. Nao remove automaticamente outra instalacao.
qosi_conflicts=()
for qosi_package in docker.io docker-compose docker-compose-v2 docker-doc \
    docker-buildx podman-docker containerd runc; do
    qosi_status="$(dpkg-query -W -f='${db:Status-Status}' "${qosi_package}" 2>/dev/null || true)"
    if [[ ${qosi_status} == installed ]]; then
        qosi_conflicts+=("${qosi_package}")
    fi
done
if (( ${#qosi_conflicts[@]} > 0 )); then
    printf '\nForam encontrados pacotes que podem conflituar com Docker CE:\n' >&2
    printf '  %s\n' "${qosi_conflicts[@]}" >&2
    printf 'Nao foram removidos. Resolve esta instalacao antes de continuar.\n' >&2
    exit 1
fi

sudo -v
sudo apt-get update
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y \
    git ansible python3-venv python3-dev build-essential python3-pip \
    ca-certificates curl gnupg lsb-release iproute2 iputils-ping \
    iperf3 tcpdump ethtool nftables jq

if [[ -d ${qosi_checkout_dir}/.git ]]; then
    printf '\nA usar o checkout existente, sem executar git pull.\n'
elif [[ -e ${qosi_checkout_dir} ]]; then
    printf 'O caminho %s ja existe e nao e um checkout Git; foi preservado.\n' \
        "${qosi_checkout_dir}" >&2
    exit 1
else
    git clone https://github.com/containernet/containernet.git "${qosi_checkout_dir}"
fi

qosi_commit="$(git -C "${qosi_checkout_dir}" rev-parse HEAD)"
qosi_marker="${qosi_state_dir}/playbook-${qosi_commit}.concluido"
printf 'Commit Containernet: %s\n' "${qosi_commit}"
printf '%s\n' "${qosi_commit}" > "${qosi_logs_dir}/containernet-commit.txt"

if [[ -e ${qosi_marker} ]]; then
    printf 'O playbook deste commit ja terminou anteriormente; a saltar esse passo.\n'
else
    # O playbook usa caminhos relativos e o nome de diretorio "containernet".
    # "nopull" evita descarregar ubuntu:trusty, usada apenas no exemplo oficial.
    # O projeto usa a sua propria imagem Ubuntu 24.04, criada no passo seguinte.
    cd "${qosi_tools_dir}"
    sudo ansible-playbook -i 'localhost,' -c local \
        "${qosi_checkout_dir}/ansible/install.yml" --skip-tags nopull
    touch "${qosi_marker}"
fi

# Ubuntu 24.04: instalar o pacote Python num venv, nunca com sudo pip.
if [[ ! -x ${qosi_venv_dir}/bin/python3 ]]; then
    python3 -m venv "${qosi_venv_dir}"
fi
"${qosi_venv_dir}/bin/python3" -m pip install "${qosi_checkout_dir}"

sudo systemctl enable --now docker
sudo systemctl enable --now openvswitch-switch

# Usa o Python exato do venv tambem com sudo, sem depender do PATH do root.
sudo "${qosi_venv_dir}/bin/python3" -c \
    'from mininet.net import Containernet; from mininet.node import OVSBridge; import docker; assert docker.from_env().ping(); print("Containernet, OVSBridge e Docker: OK")'
sudo ovs-vsctl show

"${qosi_venv_dir}/bin/python3" -m pip freeze > "${qosi_logs_dir}/python-requirements.txt"
{
    printf 'Registo UTC: %s\n' "${qosi_run_id}"
    printf 'Containernet commit: %s\n' "${qosi_commit}"
    uname -a
    "${qosi_venv_dir}/bin/python3" --version
    sudo docker version
    ovs-vsctl --version
    iperf3 --version
} > "${qosi_logs_dir}/versoes-ambiente.txt" 2>&1

printf '\nAmbiente instalado e verificacoes basicas concluidas.\n'
printf 'Python a usar: %s/bin/python3\n' "${qosi_venv_dir}"
printf 'Continua no tutorial com a construcao da imagem Docker da topologia.\n'
printf 'A instalacao ainda nao executou os testes da rede.\n'
