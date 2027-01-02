---
type: regex
name: line-1
pattern: '\{"as_of": "2027-03-09", "event": "stop_cancelled", "isin": "ZZ000000NVA8", "symbol": "NOVA\.PL"\}'
target: { source: file, path: data/journal.jsonl }
---

The expected line, every field.
