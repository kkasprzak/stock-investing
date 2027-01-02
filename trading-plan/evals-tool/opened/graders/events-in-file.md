---
type: regex
name: events-in-file
pattern: '"event":'
target: { source: file, path: data/journal.jsonl }
match: 'count:2'
---

1 lines before the run, 1 expected on top: nothing else was written.
