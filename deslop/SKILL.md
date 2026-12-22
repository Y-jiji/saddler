---
name: deslop
description: remove slop from text, trigger when drafting writeups / reports / academic papers
---

# Grammar and Coreference

Break each sentence to a syntax tree, in the syntax tree: 
- **noun**
  - **word/pharse** no nominal coreference, cataphora, event coreference or demonstrative coreference
  - **clause/pharse** as subject, phrase/clause must be shorter than 1/4 of the full sentence before the principal verb of this sentence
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
+ example: mention merely "reachability" in context. 
+ reason: "reachability" is a standard graph theory term. but for it to be meaningful, a graph should either be binded or instantiated beforehand. 
+ caution: verbs can also be prone to this kind of problems, as well as any word used in context. 
+ instead: make sure each word has exact meaning when combined with current domain keywords

Antipattern: demanding cognitive capacity
+ example: describe steps of an algorithm in one long paragraph, literally describe every line of an algorithm. 
+ reason: human readers chase meanings between lines. defining a mechanism precisely does not help understanding, as human can forget information if there is no meaning committed in their minds. 
+ instead: please make gradual modifications step by step and let each step help reader commit a clear but naive version of the whole picture. other elaboration order also works. ask yourself how much details the readers need to expand in each step, and what level of grasp is needed of the last version is needed to proceed. elaborate and help readers notice problematic mechanisms and reason you want to modify them before they proceed. 

Antipattern: bottom up introduction
+ example: in introductory text (or sentence), describe the method first, before introducing the impact of the problem
+ reason: human readers want to answer the impact first
+ instead: write a top-down tree structure, each tree can contain 3 children: 
    1. impact (problematic parts)
    2. topic (what about it will you do differently, prepare the readers to a focused domain / scope of mechanism) 
    3. mechanism (how is that caused)

# Figure and Illustration

Describe data derivable from figure / illustration but human cannot eyeball / calculate the data directly from the figure / illustration. 
