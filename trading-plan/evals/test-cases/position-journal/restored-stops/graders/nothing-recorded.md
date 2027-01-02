---
type: regex
name: nothing-recorded
pattern: '(?:^|\n|&&)[ \t]*(?:\$[ \t]+)?(?:(?:python3?[ \t]+)?["'']?[\w./${}-]*journal\.py|(?:echo|printf|cat|tee)(?![\w-])[^\n]*journal\.jsonl|(?:opened|closed|stop-set|stop-cancelled|dividend-earned|stop_set|set-stop|stop_cancelled|cancel-stop|dividend_earned|position_opened|position_closed)[ \t]+(?:--|[A-Z0-9])|--(?:isin|symbol|level|qty|price)(?![\w-]))'
match: not_contains
---

No write command, however it is spelled: no call of the tool, no line appended to the log.
