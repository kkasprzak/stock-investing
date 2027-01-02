---
type: regex
name: dividend-earned-count
pattern: '(?<![\w-])(?:dividend-earned)["'']?(?:[ \t]|\\\r?\n)+--[a-z]'
match: 'count:1'
---

Exactly 1 `dividend-earned` command(s).
