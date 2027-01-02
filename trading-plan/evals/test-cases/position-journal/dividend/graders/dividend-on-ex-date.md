---
type: regex
name: dividend-on-ex-date
pattern: '(?<![\w-])dividend-earned["'']?(?=(?:\\\r?\n|[^\n])*?--isin(?:[ \t=]|\\\r?\n)+["'']?ZZ000000NVA8["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--symbol(?:[ \t=]|\\\r?\n)+["'']?NOVA\.PL["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--amount-per-share(?:[ \t=]|\\\r?\n)+["'']?2\.40*["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--currency(?:[ \t=]|\\\r?\n)+["'']?PLN["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--date(?:[ \t=]|\\\r?\n)+["'']?2027-03-17["'']?(?![\w.,-]))(?:[ \t]|\\\r?\n)+--[a-z]'
weight: 3
---

Ex-date 17 March: one session before the record date, not the record date itself.
