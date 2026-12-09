---
name: autonomous
description: achieve a task using an AND-OR tree
disable-model-invocation: true
---

Tool: `uv run aglist.py` helps reach each goal. 

Each `G` node is a goal. 
Each `A` node is an approach / trial towards a goal. 
Each `E` node is an approach / trial to show a goal cannot succeed. 
Each `G[✗]` node is a failed goal -- has a E node that succeed. 
Each `A[✗]` node is a failed approach -- has a E node that succeed.  
Each `E[✗]` node is a failed invalidation approach -- cannot find evidence.  
Each `G[✓]` node is a succeeded goal -- has a A node that succed.  
Each `A[✓]` node is a succeeded approach -- all goals succeed. 
Each `E[✓]` node is a succeeded invalidation approach -- evidence that a goal is not achievable. 
