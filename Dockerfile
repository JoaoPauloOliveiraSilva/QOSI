FROM ubuntu:24.04

# Ferramentas para os tres routers que alojarao as VNFs nas fases seguintes.
# Nao se configuram aqui classificacao, policiamento ou monitorizacao.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       ca-certificates ethtool iproute2 iputils-ping net-tools nftables \
       procps python3 tcpdump \
    && rm -rf /var/lib/apt/lists/*
COPY vnfs/classificacao/regras.nft /etc/qosi/classificacao.nft
COPY vnfs/policiamento/configurar.sh /etc/qosi/configurar-policia.sh
COPY vnfs/monitorizacao/exporter.py /usr/local/bin/qosi-monitor.py
CMD ["/bin/bash"]
