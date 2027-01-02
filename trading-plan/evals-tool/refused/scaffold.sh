#!/usr/bin/env bash
# The invented journal this case starts from.
set -euo pipefail
mkdir -p data
cat > data/journal.jsonl <<'JOURNAL'
{"as_of": "2027-02-08", "event": "position_opened", "isin": "ZZ000000NVA8", "symbol": "NOVA.PL", "name": "Nova Systems", "role": "momentum", "qty": 100, "price": 50.0, "currency": "PLN"}
{"as_of": "2027-03-01", "event": "stop_set", "isin": "ZZ000000NVA8", "symbol": "NOVA.PL", "level": 46.0, "currency": "PLN"}
{"as_of": "2027-03-17", "event": "dividend_earned", "isin": "ZZ000000NVA8", "symbol": "NOVA.PL", "amount_per_share": 2.4, "currency": "PLN"}
JOURNAL
