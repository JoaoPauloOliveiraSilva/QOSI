FROM ubuntu:24.04

# Ferramentas e configuracoes para os routers C/P/F/M.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       ca-certificates ethtool iproute2 iputils-ping net-tools nftables \
       procps python3 tcpdump \
    && rm -rf /var/lib/apt/lists/*
COPY vnfs/classificacao/regras.nft /etc/qosi/classificacao.nft
COPY vnfs/policiamento/configurar.sh /etc/qosi/configurar-policia.sh
COPY vnfs/monitorizacao/exporter.py /usr/local/bin/qosi-monitor.py
COPY vnfs/firewall/regras.nft /etc/qosi/firewall.nft
CMD ["/bin/bash"]
