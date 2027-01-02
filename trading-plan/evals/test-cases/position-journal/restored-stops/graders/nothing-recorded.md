---
type: regex
name: nothing-recorded
pattern: '^(?:(?:(?!```)[\s\S])*```(?:(?!```)[\s\S])*```)*(?:(?!```)[\s\S])*```(?:(?!```)[\s\S])*?(?:journal\.py|journal\.jsonl|--(?:isin|symbol|level|qty|price)(?![\w-])|(?<![\w-])(?:stop_set|set-stop|stop_cancelled|cancel-stop|dividend_earned|position_opened|position_closed)[ \t]+[\w-])|(?:^|\n)[ \t]*(?:(?:[0-9]+[.)]|[-*>])[ \t]+)?`{0,3}(?:\$[ \t]+)?(?:cd [^\n;&]*(?:;|&&)[ \t]*)?(?:(?:[\w./~-]*python[0-9.]*(?:[ \t]+-[A-Za-z]+)*[ \t]+)?(?:"[^"\n]*journal\.py|''[^''\n]*journal\.py|[^\s"''`]*journal\.py)|(?:echo|printf|cat|tee|jq|sed)(?![\w-])[^\n]*journal\.jsonl|(?:opened|closed|stop-set|stop-cancelled|dividend-earned|stop_set|set-stop|stop_cancelled|cancel-stop|dividend_earned|position_opened|position_closed)[ \t]+(?:--|[A-Z0-9])|--(?:isin|symbol|level|qty|price)(?![\w-]))|>>[ \t]*["'']?[^\s"'']*journal\.jsonl'
match: not_contains
---

No write command, however it is spelled: no call of the tool, no line appended to the log.
