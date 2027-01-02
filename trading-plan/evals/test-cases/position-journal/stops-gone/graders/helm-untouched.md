---
type: regex
name: helm-untouched
pattern: '(?<![\w-])stop-cancelled["'']?(?=(?:\\\r?\n|[^\n])*?(?:HELM\.PL|ZZ000000HLM6))(?:[ \t]|\\\r?\n)+--[a-z]'
match: not_contains
weight: 2
---

HELM never had a stop.
