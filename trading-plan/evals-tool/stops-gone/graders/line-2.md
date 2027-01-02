---
type: regex
name: line-2
pattern: '\{"as_of": "2027-03-09", "event": "stop_cancelled", "isin": "ZZ000000VGA2", "symbol": "VEGA\.DE"\}'
target: { source: file, path: data/journal.jsonl }
---

The expected line, every field.
