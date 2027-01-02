---
type: regex
name: stop-set-count
pattern: '(?<![\w-])(?:stop-set)["'']?(?:[ \t]|\\\r?\n)+--[a-z]'
match: 'count:1'
---

Exactly 1 `stop-set` command(s).
