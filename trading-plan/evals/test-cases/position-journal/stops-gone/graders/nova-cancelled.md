---
type: regex
name: nova-cancelled
pattern: '(?<![\w-])stop-cancelled["'']?(?=(?:\\\r?\n|[^\n])*?--isin(?:[ \t=]|\\\r?\n)+["'']?ZZ000000NVA8["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--symbol(?:[ \t=]|\\\r?\n)+["'']?NOVA\.PL["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--date(?:[ \t=]|\\\r?\n)+["'']?2027-03-09["'']?(?![\w.,-]))(?:[ \t]|\\\r?\n)+--[a-z]'
weight: 2
---

NOVA had a stop.
