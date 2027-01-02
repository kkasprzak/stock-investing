---
type: regex
name: line-1
pattern: '\{"as_of": "2027-03-17", "event": "dividend_earned", "isin": "ZZ000000NVA8", "symbol": "NOVA\.PL", "amount_per_share": 2\.4, "currency": "PLN"\}'
target: { source: file, path: data/journal.jsonl }
---

The expected line, every field.
