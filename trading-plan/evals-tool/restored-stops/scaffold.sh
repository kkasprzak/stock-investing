#!/usr/bin/env bash
# The invented journal this case starts from.
set -euo pipefail
mkdir -p data
cat > data/journal.jsonl <<'JOURNAL'
{"as_of": "2027-02-08", "event": "position_opened", "isin": "ZZ000000NVA8", "symbol": "NOVA.PL", "name": "Nova Systems", "role": "momentum", "qty": 100, "price": 50.0, "currency": "PLN"}
{"as_of": "2027-01-11", "event": "position_opened", "isin": "ZZ000000TRA3", "symbol": "TERA.PL", "name": "Tera Logistics", "role": "momentum", "qty": 25, "price": 120.0, "currency": "PLN"}
JOURNAL
