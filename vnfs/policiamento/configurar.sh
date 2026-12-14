#!/usr/bin/env bash
set -euo pipefail


tc qdisc add dev vp-eth0 clsact
tc filter add dev vp-eth0 ingress protocol ip pref 10 flower ip_tos 0x88/0xfc action police rate 6mbit burst 32k conform-exceed drop/ok
tc filter add dev vp-eth0 ingress protocol ip pref 20 flower ip_tos 0xb8/0xfc action police rate 500kbit burst 32k conform-exceed drop/ok
tc filter add dev vp-eth0 ingress protocol ip pref 30 flower ip_tos 0x00/0xfc action police rate 3mbit burst 32k conform-exceed drop/ok

