#!/usr/bin/env bash
# The invented journal this case starts from.
set -euo pipefail
mkdir -p data
cat > data/journal.jsonl <<'JOURNAL'
{"as_of": "2026-09-14", "event": "position_opened", "isin": "ZZ000000HLM6", "symbol": "HELM.PL", "name": "Helm Holding", "role": "passive", "qty": 40, "price": 80.0, "currency": "PLN"}
JOURNAL
