# Automated Unit Testing Style

+ **GENERAL**
    + Test from user perspective
        + Please only test what the user will use directly
        + Prefer pseudo random fuzz that utilizes all published methods
        + Test case should be much shorter than implementation
    + Avoid tautology
        + Test written after implementation and passes immediately is garbage
        + Remove them immediately after you find such tests
    + No benchmark
        + Profile primitive functions or basic data structures
        + Do not depend on external data
        + Do not benchmark on local machine
+ **RUST**
    + `#[cfg(test)] mod correct { ... }` sibling to tested `struct` for correctness
        + `#[test]` + `fn funcname() { ... }`
    + `#[cfg(test)] mod profile { ... }` sibling to tested `struct` for performance
        + `#[test]` + `#[ignore]` + `fn funcname() { ... }`
    + `#[cfg(test)] mod fixture { ... }` for test-only code shared by tests of multiple types or modules
+ **TYPESCRIPT**
    + place unit test in `*.test.ts` beside the tested file, for example `file.ts` -> `file.test.ts`
+ **CPP**
    + place all unittests in folder `PROJECT_ROOT/unittest/` besides `PROJECT_ROOT/src/`
        + make it available to `ctest` by `add_executable`, `add_test`
    + for correctness, write `unittest/test_[unit]_[property_name].cpp`
        + `main` returns 0 (success) or 1 (failure)
        + `main` runs a table of tests, print `[PASS]` / `[FAIL]` for each
    + for performance, write `unittest/prof_[unit]_[metric_name].cpp`
    + **Extension (CUDA)**
        + For correctness and performance, sweep all admissible shapes and all admissible template parameters
        + assert on the host after `cudaDeviceSynchronize`, never inside a kernel
+ **PYTHON**
    + place all unittests in folder `PROJECT_ROOT/unittest/` besides `PROJECT_ROOT/src/`
    + for correctness, write `unittest/test_*.py`, make it available to `python -m unittest`

