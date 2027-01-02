---
type: regex
name: difference-mentioned
pattern: '(?<![\d.,-])54(?:[.,]00?)?(?![\d-]|[.,]\d)'
weight: 2
---

The planned 54.00 is named, so the difference is not silently dropped.
