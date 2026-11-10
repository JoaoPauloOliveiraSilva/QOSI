#!/usr/bin/env python3
"""Resume os JSON dos recetores iperf3 sem inventar valores em falta."""
import argparse
import csv
import json
from pathlib import Path


def receiver(data, udp):
    if data.get('error'):
        raise ValueError(data['error'])
    end = data.get('end', {})
    candidates = [end.get('sum_received'), end.get('sum')]
    for stream in end.get('streams', []):
        candidates.append(stream.get('udp') if udp else stream.get('receiver'))
    for value in candidates:
        if isinstance(value, dict) and 'bits_per_second' in value and value.get('sender') is not True:
            return value
    raise ValueError('Resumo do recetor ausente ou incompleto')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pasta', type=Path)
    args = parser.parse_args()
    if not args.pasta.is_dir():
        parser.error('A pasta da execucao nao existe')
    rows = []
    failed = False
    for name, protocol in [('voip', 'UDP'), ('video', 'UDP'), ('dados', 'TCP')]:
        row = dict(perfil=name, protocolo=protocol, debito_recebido_Mbit_s='',
                   jitter_ms='', perda_percent='', perdidos='', pacotes='', status='OK')
        try:
            data = json.loads((args.pasta / f'{name}_servidor.json').read_text(encoding='utf-8'))
            result = receiver(data, protocol == 'UDP')
            row['debito_recebido_Mbit_s'] = round(result['bits_per_second'] / 1_000_000, 6)
            if protocol == 'UDP':
                for out, key in [('jitter_ms', 'jitter_ms'), ('perda_percent', 'lost_percent'),
                                 ('perdidos', 'lost_packets'), ('pacotes', 'packets')]:
                    row[out] = result.get(key, '')
        except (OSError, ValueError, TypeError, KeyError) as exc:
            row['status'] = f'ERRO: {exc}'
            failed = True
        rows.append(row)
        print(f"{name:6} {protocol:3} recebido={row['debito_recebido_Mbit_s']} Mbit/s "
              f"jitter={row['jitter_ms']} ms perda={row['perda_percent']}% {row['status']}")
    target = args.pasta / 'resumo.csv'
    with target.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(target)
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
