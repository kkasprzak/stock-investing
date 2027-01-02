---
type: regex
name: closed-count
pattern: '(?<![\w-])(?:closed)["'']?(?:[ \t]|\\\r?\n)+--[a-z]'
match: 'count:1'
---

Exactly 1 `closed` command(s).
