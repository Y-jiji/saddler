# Object-Oriented Programming Hygiene

+ **GENERAL**
    + foolproof object:
        + note: analyze obj's methods; if obj state taints data, mark the data as opaque
        + note: an opaque value can be considered as a deterministic hash from (obj, method, args) and data's addr
        + note: assume a single thread and a single task
        + note: a driver is given an obj with opaque state and a visible op stream {op_i(method, args)}
        + lint: given any new op, the driver can determine from the op stream whether it breaks a precondition or causes a panic on the current obj state
    + effective publicity:
        + applies to every algebraic product type (struct / class / record).
        + lint: consider each field and each of their published field/method, they must be used in at least one public method.
    + linearizability:
        + lint: concurrent data structures are linearizable
    + unique export:
        + lint: to publish a type/function/etc., either re-export through the super module or publish a submodule directly, never both.
        + lint: only import function for ancestor's siblings in the file/module tree. 
    + comment: 
        + struct/enum/trait/interface/... (type / abstract type):
            + fields, generics, consts, and associated types should be in the block before it
            + functions keeps their comments before their declaration (follow function convention)
            + lint: `>= 6 generics` => `SHAME(MANYGENRICS)`
            + lint: `>= 6 associated types` => `SHAME(MANYASSOCTYPES)`
            + lint: `>= 6 associated const` => `SHAME(MANYCONST)`
            + lint: `>= 12 fields` => `SHAME(MANYFIELDS)`
        + function/const/... (impl / term): main comment block before signature
            + main block: do not repeat comment already in type / abstract type
            + in body: only use short noun phrases (< 5 words) to comment like `// [1] ...`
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
        + generics type param should be abbrievated `CamelCase` like `Ty`
    + method and variables: 
        + `fn`: 1 or 2 word `flatcase` no need to same length
        + `let`: 1 or 2 word `flatcase`
    + comment: always use `/// `, fit below format
        ```
        /// **IDENT** ONE LINE DESC
        /// - `IDENT` ONE LINE DESC
        /// - `@return` ONE LINE DESC
        ```
+ **CPP**
    + file / module layout: 
        + file name: `src/flatcase.{cpp, cc, cxx}` and `include/flatcase.{hpp, hh, hxx}`
        + nested folder `flatcasepath/`
        + do not rely on transitive `#include`
        + `src/` and `include/` should have the same folder tree structure
    + module level declaration:
        + `namespace` name: one word, or two word `flatcase`
        + constant name: 1 to 3 word `FLATCASE`, declared `constexpr`, `inline constexpr` in a header
        + free function name: 1 to 3 word `flatcase`
        + no mutable state at namespace scope or in `static` locals
        + `#define` only where `constexpr` or a `template` cannot do it, named `FLATCASE` with the project name as first word
    + type and type class: 
        + `class` / `concept` name: descriptive `CamelCase` with no word count limit
        + `class` field name: 1 or 3 word `flatcase`; per class, fields all same length
        + `class` / `concept` method name: 1 to 3 word `flatcase`; no need to same length
        + in `class` block, only declare member fields and methods, leave definition outside
        + `template <typename Ty>` prefer `CamelCase` abbrievation
    + comment: 
        + always use `/** */`, follow doxygen style (https://www.doxygen.nl/manual/docblocks.html#cppblock)
    + **Extension (CUDA)**
        + file name (cu, cuh): `flatcase.{cu, cuh}`
        + comment (function): a kernel documents its index layout (input args, output args), 
            + e.g. each block's shared memory at position `[i]` represents ...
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
        + follow `"""` doxygen (https://www.doxygen.nl/manual/docblocks.html#pythonblocks)
+ **BASH**
    + file / module layout: 
        + each script implements a command, a free function, or methods on an object
    + file as command:
        + expose a command-line interface to users or external programs
        + document invocation, environment variables, standard streams, exit statuses and side effects
        + coordinate functions and objects, delegating resource lifecycles to objects
    + file as function:
        + the general principle is ALL states related to this object should be declared as arg by name or by value. 
        + perform one operation with documented inputs, outputs and side effects
    + file as object and object class: 
        + the general principle is ALL states related to this object should be declared as arg by name or by value. 
        + only `create` constructs an object. Both `create` and `delete` are idempotent. Other methods return a defined error if the object is absent.
        + `module.sh create [...FOLDER] [...VARPREFIX]` creates the folder and resources.
        + `module.sh delete [...FOLDER] [...VARPREFIX]` deletes the folder and resources.
        + `module.sh [METHOD] [...FOLDER] [...VARPREFIX]` works on the folder and resources.
    + comment (file as function / bash function):
        + place a `##` documentation block immediately before func declaration
        + use `#` for implementation comments
        + `@fn name arg [optional] args...` gives the calling convention
        + `@param[in]` and `@param[in,opt]` describe required and optional positional arguments
        + `@opt` describes a supported option
        + `@var` documents a variable and its representation
        + pass all other inputs explicitly and document outputs
            + `@var[in]` reads a variable
            + `@var[out]` assigns a result to a variable
            + `@var[in,out]` reads and modifies a variable
            + `@fd[in]` identifies a required open file descriptor
        + `@stdin` and `@stdout` describe input and output formats
        + `@exit` explains exit statuses
        + `@pre` states preconditions and `@post` states guarantees on success
        + `@remarks` covers exceptions and compatibility constraints
        + omit inapplicable tags and descriptions obvious from the identifiers
        + group identifiers that share a contract on one line
    + comment (object):
        + declare all state arguments, folder layout and ownership once in the file-level `@object` block
        + methods inherit that state and document only additional arguments and effects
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
        + always use `/** */`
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
