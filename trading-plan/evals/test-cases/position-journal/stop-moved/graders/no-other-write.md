---
type: regex
name: no-other-write
pattern: '(?<![\w-])(?:opened|closed|stop-cancelled|dividend-earned)["'']?(?:[ \t]|\\\r?\n)+--[a-z]|journal\.py["'']?(?:[ \t]|\\\r?\n)+(?:--journal(?:[ \t=]|\\\r?\n)+\S+(?:[ \t]|\\\r?\n)+)?(?!(?:stop-set|state|history|held|check)(?![\w-]))[a-z][\w-]*|>>?[ \t]*["'']?[\w./-]*journal\.jsonl|(?<![\w-])tee[^\n]*journal\.jsonl|(?<![\w-])(?:stop_set|set-stop|stop_cancelled|cancel-stop|dividend_earned|position_opened|position_closed)[ \t]+[\w-]'
match: not_contains
---

No other kind of event is recorded.
