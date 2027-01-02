---
type: regex
name: line-1
pattern: '\{"as_of": "2027-03-09", "event": "stop_set", "isin": "ZZ000000NVA8", "symbol": "NOVA\.PL", "level": 53\.5, "currency": "PLN"\}'
target: { source: file, path: data/journal.jsonl }
---

The expected line, every field.
