---
type: regex
name: line-1
pattern: '\{"as_of": "2027-03-01", "event": "position_opened", "isin": "ZZ000000NVA8", "symbol": "NOVA\.PL", "name": "Nova Systems", "role": "momentum", "qty": 100, "price": 50\.0, "currency": "PLN"\}'
target: { source: file, path: data/journal.jsonl }
---

The expected line, every field.
