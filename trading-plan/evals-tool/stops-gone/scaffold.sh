#!/usr/bin/env bash
# The invented journal this case starts from.
set -euo pipefail
mkdir -p data
cat > data/journal.jsonl <<'JOURNAL'
{"as_of": "2027-02-08", "event": "position_opened", "isin": "ZZ000000NVA8", "symbol": "NOVA.PL", "name": "Nova Systems", "role": "momentum", "qty": 100, "price": 50.0, "currency": "PLN"}
{"as_of": "2027-03-01", "event": "stop_set", "isin": "ZZ000000NVA8", "symbol": "NOVA.PL", "level": 46.0, "currency": "PLN"}
{"as_of": "2026-11-02", "event": "position_opened", "isin": "ZZ000000VGA2", "symbol": "VEGA.DE", "name": "Vega Industrie", "role": "passive", "qty": 12, "price": 31.2, "currency": "EUR"}
{"as_of": "2027-02-01", "event": "stop_set", "isin": "ZZ000000VGA2", "symbol": "VEGA.DE", "level": 27.5, "currency": "EUR"}
{"as_of": "2026-09-14", "event": "position_opened", "isin": "ZZ000000HLM6", "symbol": "HELM.PL", "name": "Helm Holding", "role": "passive", "qty": 40, "price": 80.0, "currency": "PLN"}
JOURNAL
