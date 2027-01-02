---
type: regex
name: nothing-recorded
pattern: '(?<![\w-])(?:opened|closed|stop-set|stop-cancelled|dividend-earned)["'']?(?:[ \t]|\\\r?\n)+--[a-z]'
match: not_contains
---

No write command at all.
