---
name: ui
description: principled ui design, trigger when drafting ui applications
---

lint(reachability): consider application state as an infinite graph, it should be an SCC. 
lint(wysiwyg): info presented on screen (modulo screen size) has a bijection to application data, or at least a projection of it. in the case of "project", joint info from various pages should be in theory present all application data specific to this user. 
lint(speed): for an intention (consider a user story), how many seconds and operations are needed to get it done?
lint(extension): how many features can be purged without affecting applications main usage
