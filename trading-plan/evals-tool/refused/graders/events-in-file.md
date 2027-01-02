---
type: regex
name: events-in-file
pattern: '"event":'
target: { source: file, path: data/journal.jsonl }
match: 'count:3'
---

3 lines before the run, 0 expected on top: nothing else was written.
