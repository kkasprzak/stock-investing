---
type: regex
name: line-1
pattern: '\{"as_of": "2027-03-09", "event": "position_closed", "isin": "ZZ000000NVA8", "symbol": "NOVA\.PL", "qty": 100, "price": 44\.8, "currency": "PLN"\}'
target: { source: file, path: data/journal.jsonl }
---

The expected line, every field.
