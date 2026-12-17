---
name: deslop
description: remove slop from text, trigger when drafting writeups / reports / academic papers
---

# Grammar

Break each sentence to a syntax tree. 

**Adverb**
- **Word** forbidden
- **Phrase** manner => `by`; time => `before` `after`; frequency => `once every ...`
- **Clause** reason => `because`; condition => `if`; time `before` `after`; trigger `when`; place `where`; consequence `such that`

**Adjective**
- **Word** must adjacent to the word it decorates
- **Pharse/Clause** forbidden

**Noun**
- **Word/Phrase** must either be a binder (like `∀ x : ...` and `∃ x : ...`). or a binding/rebinding to a noun before with exact same wording, no further than 2 sentences. or to an artifact (like figure) with exact same wording. 
- **Clause** forbidden

# Data / Figure

**Number** For each sentence, mention at most one metric number. 
