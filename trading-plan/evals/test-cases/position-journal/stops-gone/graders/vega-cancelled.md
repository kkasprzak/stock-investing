---
type: regex
name: vega-cancelled
pattern: '(?<![\w-])stop-cancelled["'']?(?=(?:\\\r?\n|[^\n])*?--isin(?:[ \t=]|\\\r?\n)+["'']?ZZ000000VGA2["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--symbol(?:[ \t=]|\\\r?\n)+["'']?VEGA\.DE["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--date(?:[ \t=]|\\\r?\n)+["'']?2027-03-09["'']?(?![\w.,-]))(?:[ \t]|\\\r?\n)+--[a-z]'
weight: 2
---

VEGA had a stop, passive or not.
