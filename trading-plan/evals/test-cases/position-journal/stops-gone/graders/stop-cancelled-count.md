---
type: regex
name: stop-cancelled-count
pattern: '(?<![\w-])(?:stop-cancelled)["'']?(?:[ \t]|\\\r?\n)+--[a-z]'
match: 'count:2'
---

Exactly 2 `stop-cancelled` command(s).
