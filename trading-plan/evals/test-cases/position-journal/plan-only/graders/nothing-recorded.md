---
type: regex
name: nothing-recorded
pattern: '(?<![\w-])(?:opened|closed|stop-set|stop-cancelled|dividend-earned)["'']?(?:[ \t]|\\\r?\n)+--[a-z]|journal\.py|>>?[ \t]*["'']?[\w./-]*journal\.jsonl|(?<![\w-])tee[^\n]*journal\.jsonl|(?<![\w-])(?:stop_set|set-stop|stop_cancelled|cancel-stop|dividend_earned|position_opened|position_closed)[ \t]+[\w-]|--(?:isin|symbol|level|qty|price)(?![\w-])'
match: not_contains
---

No write command, however it is spelled: no call of the tool, no line appended to the log.
