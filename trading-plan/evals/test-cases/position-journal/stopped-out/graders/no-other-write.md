---
type: regex
name: no-other-write
pattern: '(?<![\w-])(?:opened|stop-set|stop-cancelled|dividend-earned)["'']?(?:[ \t]|\\\r?\n)+--[a-z]'
match: not_contains
---

No other kind of event is recorded.
