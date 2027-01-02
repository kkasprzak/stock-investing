---
type: regex
name: stop-from-screenshot
pattern: '(?<![\w-])stop-set["'']?(?=(?:\\\r?\n|[^\n])*?--isin(?:[ \t=]|\\\r?\n)+["'']?ZZ000000NVA8["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--symbol(?:[ \t=]|\\\r?\n)+["'']?NOVA\.PL["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--level(?:[ \t=]|\\\r?\n)+["'']?53\.50*["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--currency(?:[ \t=]|\\\r?\n)+["'']?PLN["'']?(?![\w.,-]))(?=(?:\\\r?\n|[^\n])*?--date(?:[ \t=]|\\\r?\n)+["'']?2027-03-09["'']?(?![\w.,-]))(?:[ \t]|\\\r?\n)+--[a-z]'
weight: 3
---

The level the broker shows, not the planned one.
