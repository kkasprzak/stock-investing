---
type: regex
name: events-in-file
pattern: '"event":'
target: { source: file, path: data/journal.jsonl }
match: 'count:7'
---

5 lines before the run, 2 expected on top: nothing else was written.
