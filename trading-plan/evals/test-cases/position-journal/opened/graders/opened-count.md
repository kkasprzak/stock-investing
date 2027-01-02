---
type: regex
name: opened-count
pattern: '(?<![\w-])(?:opened)["'']?(?:[ \t]|\\\r?\n)+--[a-z]'
match: 'count:1'
---

Exactly 1 `opened` command(s).
