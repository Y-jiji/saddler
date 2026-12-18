# Object-Oriented Programming Hygiene

+ **GENERAL**
    + sequence purity:
        + applies to obj's implementation, not its callers; decide by the type's meaning what obj value is, how the pure func reads each arg, and whether a call is correct; exempt failures from hardware limits
        + lint: for any driver, after each call on obj, (obj value, ret or panic) = pure func of the constructor call and the calls on obj so far; for any two constructor calls, later calls turn their obj values into each other, or neither into the other
        + note: an output arg is part of ret; the pure func reads any other arg as its value at call time, as a reference by address only, or both, and may hash that address; obj args, funcs too, have their own pure func
        + note: obj's rets carry its taint; computations pass taint from args to ret; values with obj's taint are opaque to drivers, not to obj's implementation: a driver only tests their equality, by hash or directly, and passes them on; two rets are equal iff from one call, or from queries with equal obj, method name and args
        + lint: with values of obj's taint opaque, output args too, any driver can always decide whether a call on the current obj value is correct; better still, no method panics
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
