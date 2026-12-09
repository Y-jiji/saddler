---
name: fig
description: applicable to illustrations and plots
disable-model-invocation: true
---

# Reference File

`layout/`: layout functions for diagram
- x
- x

`palette/`
- `paper.md`: fixed color palette for diagram

`gallery/` 
- `ev-*`: timeline/dataflow/controlflow
- `dt-*`: data structure (pointer, cursor, array, tree, etc.)
- `hw-*`: hardware/architecture

# Scripting

**PYTHON**
- it should run like `uv run script.py [INPUT_FILE] [INPUT_FILE2] ... -- [OUTPUT_FILE1] [OUTPUT_FILE2]`
- use uv to manage the script; input from fs should be taken as args; output files should list as args
