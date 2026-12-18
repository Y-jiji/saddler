# Object-Oriented Programming Hygiene

+ **GENERAL**
    + sequence purity:
        + op := method name and args; (obj, ret) = op.method(obj, args); op seq := the ops run on one obj, in order
        + start value := the obj value a constructor call gives
        + reach: value b is reached from value a when some op seq turns a into b
        + lint: every obj value is reached from a start value
        + lint: for any two start values, either each is reached from the other, or neither is
        + note: code that turns obj into a value no op seq reaches from its current value is not an op; it is an eliminator followed by a constructor
        + note: an op that takes obj by value and gives it back in its ret is a mutation
        + note: an eliminator takes obj by value and never gives it back; it is not an op and ends the op seq; its ret is a pure func of obj value and its args
        + lint: one pure func F per type: F(start value, op seq) = (obj value, ret or panic of the last op); state outside obj value changes no ret and no panic
        + note: a ret or panic caused by a hardware limit is outside the model
        + note: an arg that serves only to carry results out of the method counts as part of ret, not as an arg
        + lint: F reads every other arg as its value at call time, as an opaque reference, or as both
        + note: a function arg is an obj with one method; what it captures is its obj value
        + lint: F sees a value obj returned only as a label, also when it comes back in an arg:
            + from a query-only op (never changes obj value): same iff same obj, method name and args, no matter when it ran
            + from a mutation: same iff same call
        + lint: F uses opaque references and labels only to tell whether two are the same, directly or through a hash
        + note: a value other code made from a ret is not a value obj returned; F reads it like any other arg
        + lint, by preference: (1) an op never panics, and reports failure in its ret; (2) an op panics only as a pure func of obj value and the op
        + lint: no op on obj needs the content of an earlier ret to be called correctly (no panic, intended result); when correctness depends on obj value, the op checks it itself and reports the result in its ret
        + note: the model checks obj, not its callers; caller code that reads obj to keep a later op on obj correct shows that obj fails
        + judge case by case:
            + which args only carry results out
            + which other args are read as values, as opaque references, or as both
            + whether an object obj returns that still refers to obj is part of obj
            + whether an outside resource obj uses is part of obj value or an input that must come in as an arg
            + which state is outside obj value
            + whether a failure is caused by a hardware limit
    + linear publicity:
        + applies to every algebraic product type (struct / class / record).
        + lint: consider each field and each of their published field/method, they must be used in at least one public method.
    + linearizability:
        + lint: concurrent data structures are linearizable
    + unique export:
        + lint: to publish a type/function/etc., either re-export through the super module or publish a submodule directly, never both.
        + lint: only import function for ancestor's siblings in the file/module tree. 
    + function lint: 
        + lint: `>= 6 args` => `SHAME(MANYARG)`
        + lint: `>= 50 lines` => `SHAME(TALLFUNC)`
        + lint: `>= 120 chars` => `SHAME(WIDEFUNC)`
+ **RUST**
    + file / module layout: 
        + `mod` name: one word, or two word `flatcase`
        + either export through `pub use` or `pub mod`, never both
    + module level declaration: 
        + `static` / `const` name should use 1 to 3 word `FLATCASE`
        + `fn` should use 1 to 3 word `flatcase`
    + type and type class: 
        + `struct` / `enum` / `trait` / `type` name : descriptive `CamelCase` with no word count limit
        + `struct` field name : 1 or 2 word `flatcase`; per struct, fields all same length
        + `enum` variant name : 1 or 2 word `CamelCase`; per enum, variants all same length
        + generics type should be abbrievated `CamelCase` like `Ty`
    + method and variables: 
        + `fn`: 1 or 2 word `flatcase`
            + always use `/// ` before func, do not comment in func bodies <= 60 words
        + `let`: 1 or 2 word `flatcase`
+ **CPP**
    + file / module layout: 
        + file name: `src/flatcase.{cpp, cc, cxx}` and `include/flatcase.{hpp, hh, hxx}`
        + nested folder `flatcasepath/`
        + do not rely on transitive `#include`
        + `src/` and `include/` should have the same folder tree structure
    + module level declaration:
        + `namespace` name: one word, or two word `flatcase`
        + constant name: 1 to 3 word `SNAKE_CAPITAL_CASE`, declared `constexpr`, `inline constexpr` in a header
        + free function name: 1 to 3 word `snake_case`
        + no mutable state at namespace scope or in `static` locals
        + helpers used only in one `src/` file go in an unnamed `namespace { ... }` there, never `static`
        + `#define` only where `constexpr` or a `template` cannot do it, named `SNAKE_CAPITAL_CASE` with the project name as first word
    + type and type class: 
        + `class` / `concept` name: descriptive `CamelCase` with no word count limit
        + `class` field name: 1 or 3 word `snake_case`; per class, fields all same length
        + `class` / `concept` method name: 1 to 3 word `snake_case`
        + in `class` block, only declare member fields and methods, leave definition outside
        + `template <typename Ty>` prefer `CamelCase` abbrievation
    + comment: 
        + always use `/** */` before a function, follow doxygen style
        + use labels to comment like `// [1] ...`, `// [2] ...`, ... in a function body's top-level indent
    + **Extension (CUDA)**
        + file name (cu, cuh): `flatcase.{cu, cuh}`
        + comment (function): a kernel documents its index layout, not its arithmetic
+ **TYPESCRIPT**
    + file / module layout: 
        + file name: `kebab-case.ts`
        + configure module resolution in each package: `folder` -> `folder/index.ts`
        + export through `export ... from { ... }`
        + only import from ancestors' direct siblings in folder tree
    + module level declaration:
        + `const` name : literal constant 1 to 3 words `CAPITAL_SNAKE`, otherwise 1 or 2 word `camelCase`
        + we do not allow globally mutable state including closure that captures other variables
    + type and type class: 
        + `type` / `interface` name : descriptive `CamelCase` with no word count limit
        + `type` / `interface` field name : 1 to 3 word `camelCase`; per struct, fields all same length
        + we don't use `class`. instead we define `export interface InterfaceName { ..., methodA: (...) => Type }`
            + use explicit function `export function newInterfaceName(...): InterfaceName { ... }`
            + implement methods as `function methodA(self: InterfaceName, ...): Type { ... }`, use `newInterfaceName` to mount it on creation. 
        + one exported `interface` per file / module
    + method and variables: 
        + method names are 1 to 3 word `camelCase`
        + variable names are 1 to 3 word `camelCase`
    + comment: 
        + always use `/** */`, do not comment in function bodies, follow doxygen style
    + **Extension (TSX)**
        + file name (tsx): `ComponentName.tsx`
        + type name (tsx): `ComponentNameProps` 
        + props destructured in the signature, never read through one `props` binding
        + handler name : `onEventName` as a prop, rename to `handleEventName` during destructuring
        + state binding : `const [thing, setThing] = useState<T>(...)`, setter is the field name under a `set` prefix
    + **Extension (SVELTE)**
        + file name (svelte, svelte.ts): `ComponentName.svelte`, `kebab-case.svelte.ts`
        + type name (svelte): `ComponentNameProps`
        + props destructured in `let { ... }: ComponentNameProps = $props()`, never read through one `props` binding
        + handler name : `onEventName` as a prop, `handleEventName` in the body
+ **PYTHON**
    + file / module layout: 
        + managed by `uv`: `pyproject.toml` at the root, code in `src/<package>/`, commands exposed through `[project.scripts]`
        + file / package name: one word, or two word `flatcase`
        + either re-export through `__init__.py` or import the submodule directly, never both
    + module level declaration: 
        + constant name: 1 to 3 word `SNAKE_CAPITAL_CASE`, annotated `Final`
        + `def` name: 1 to 3 word `flatcase`
        + no module level mutable state
    + type and type class: 
        + `class` / `Protocol` / `TypedDict` / `Enum` / `dataclass` name: descriptive `CamelCase` with no word count limit
        + field name: 1 or 2 word `flatcase`; per class, fields all same length
        + `Enum` member name: 1 or 2 word `SNAKE_CAPITAL_CASE`; per enum, members all same length
    + method and variables: 
        + method name: 1 or 2 word `flatcase`
        + local / parameter name: 1 or 2 word `flatcase`
        + annotate every parameter and return, no bare `Any`
    + comment: 
        + always use `"""..."""` as the first statement of the item, do not comment in function bodies; per block at most 60 words
