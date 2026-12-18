---
name: deslop
description: remove slop from text, trigger when drafting writeups / reports / academic papers
---

# Grammar and Coreference

Break each sentence to a syntax tree, in the syntax tree: 
- **noun**
  - **word/pharse** no nominal coreference, cataphora, event coreference or demonstrative coreference
  - **clause** not as subject
- **verb**
  - **word/phrase** no passive voice
- **adverb**
  - **word** forbid
  - **phrase** forbid adverbs for extent
  - **clause** allow
- **adjective**
  - **word** must adjacent to the word it decorates
  - **phrase** forbid non-finite verb as adjective
  - **clause** forbid

# Domain and Concept

Given the domain, a concept should have an immediate unique definition.
Same concept should be represented with exact same words and exact same part-of-speech.

Antipattern: implicit name binding
+ example: mention "reachability" in context. 
+ reason: "reachability" is a standard graph theory term. but for it to be meaningful, a graph should either be binded or instantiated. 

# Figure and Illustration

Describe data derivable from figure / illustration but human cannot eyeball / calculate the data directly from the figure / illustration. 
