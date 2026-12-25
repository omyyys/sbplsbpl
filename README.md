# sbpl

sbpl is a self-hosted compiler and interpreter for SBPL, a small, statically typed, stack-based programming language. Both are written in SBPL. The compiler generates NASM assembly for Linux x86-64 and uses NASM and GNU `ld` to produce a native executable without a C runtime. It can also target WebAssembly.

> **Try SBPL in your browser:** [SBPL playground](https://omyyys.github.io/sbpl-playground/), [source](https://github.com/omyyys/sbpl-playground)

SBPL uses postfix notation. Values go onto a data stack, and operators and function calls take their arguments from that stack. The language supports functions with declared stack effects, local and global bindings, typed pointers, arrays, structs, generics, conditionals, loops, and a simple source preprocessor.

## Build the compiler

On Linux x86-64, install GNU Make 4.3 or later, NASM, and GNU binutils (`ld`). You can build sbpl from a single checkout without a previously installed SBPL compiler.

```sh
git clone https://github.com/omyyys/sbplsbpl.git
cd sbplsbpl
make
```

On a fresh checkout, `make` builds the compiler in three steps.

1. NASM and `ld` assemble and link [bootstrap/linux-x86_64.asm](bootstrap/linux-x86_64.asm), a snapshot of the compiler's assembly, into `build/seed`.
2. The seed compiles [src/sbpl.sbpl](src/sbpl.sbpl) into `build/stage1`. Make moves this executable to `./sbpl`.
3. `./sbpl` compiles the same source into `build/stage2` and saves the generated assembly in `build/stage2.asm`.

Once `./sbpl` exists, `make` skips the first two steps. After editing the compiler, run `make` and try your changes with `build/stage2`. Run `make install` when you're ready to replace `./sbpl`.

| Command | Effect |
| --- | --- |
| `make verify` | Use stage 2 to build stage 3 and compare their assembly byte for byte. |
| `make install` | Run verification, then replace `./sbpl` with stage 2. |
| `make rollback` | Restore the previous compiler from `build/previous` if available. |
| `make bootstrap` | Rebuild `./sbpl` from the assembly seed and save any existing compiler as `build/previous`. |
| `make wasm` | Build the interpreter used by the [playground](https://github.com/omyyys/sbpl-playground) as `build/sbpl.wasm`. |

### Refresh the bootstrap seed

Keep the existing seed as long as it can compile the current source. When adding a language feature, first implement and test it using syntax the seed understands. Refresh the seed before using the new feature in the compiler or the library files it includes.

With the [test dependencies](#tests) installed, run these commands to save the verified stage 3 assembly and test the new seed.

```sh
make verify test &&
    cp build/stage3.asm bootstrap/linux-x86_64.asm &&
    make bootstrap &&
    make verify test
```

## Run a program

The [variable binding test](tests/shared/let.sbpl) shows how to update named values with `let`. Its `while` loop counts down from 3, adding 10, 20, and 30 to a running total. The last two lines of output show the total (`60`) and the final counter value (`0`).

From the repository root, use `-o` to keep the executable in the `build/` directory created by `make`.

```sh
./sbpl -o build/let tests/shared/let.sbpl
./build/let
```

This creates `build/let`. Without `-o`, the compiler writes `let` beside the source file. To compile and run in one step, use `--run`.

```sh
./sbpl --run --output build/let tests/shared/let.sbpl
```

The interpreter uses the same parser and type checker and runs the program directly without generating any files. It reports runtime errors such as integer division by zero with their source locations.

```sh
./sbpl --interpret tests/shared/let.sbpl
```

### Command-line options

| Option | Effect |
| --- | --- |
| `--target TARGET` | Select `x86_64` (default) or `wasm` (WebAssembly with WASI). The Wasm target uses `wat2wasm` to assemble and Wasmtime for `--run`. |
| `-o FILE`, `--output FILE` | Write the executable to `FILE`. The parent directory must exist. |
| `-r`, `--run` | Run the generated executable after compilation. |
| `-s`, `--silent` | Suppress compiler and interpreter status messages. |
| `--keep-asm` | Keep the assembly file (`.asm` or `.wat`) after compilation. By default it is discarded. |
| `--interpret` | Run the program in the interpreter. |
| `--unsafe` | Skip type validation when compiling for either target. Some checks, including those for dereferencing opaque pointers, still apply. |

Pass exactly one source file. In interpreter mode, put program arguments after `--`, as in `./sbpl --interpret program.sbpl -- one two`. You cannot combine `--interpret` with `--target`, `--output`, `--run`, or `--unsafe`. Both the compiler and interpreter prefix status messages with `sbpl:`. Use `--silent` to suppress them.

For more programs, see [examples/](examples/) and [tests/shared/](tests/shared/).

### Vim

To try the [Vim syntax file](editor/sbpl.vim) from the repository root, open an SBPL file in Vim and run `:source editor/sbpl.vim`. To enable highlighting automatically, copy `editor/sbpl.vim` to `~/.vim/syntax/sbpl.vim` and add these lines to `~/.vimrc`.

```vim
syntax enable
autocmd BufRead,BufNewFile *.sbpl setfiletype sbpl
```

## SBPL basics

This complete program prints `25`.

```sbpl
include "stdio.sbpl"

func square int64 : int64 in
    dup *
end

5 square puti64
```

`5` pushes a value. In `square`, `dup` copies it and `*` multiplies the two copies. `puti64` prints and consumes the result. In postfix notation, `3 4 +` means `3 + 4`, and `3 4 + 2 *` means `(3 + 4) * 2`. Separate words and operators with whitespace. A semicolon begins a comment extending to the end of the line.

### Values, types, and operators

Integer literals have type `int64` and can be written in decimal or hexadecimal, as in `255` or `0xff`. Each integer occupies one 64-bit stack slot. Its type determines how many bytes it occupies in memory, including in arrays and struct fields.

| Bytes | Signed | Unsigned |
| --- | --- | --- |
| 1 | `int8` | `uint8` |
| 2 | `int16` | `uint16` |
| 4 | `int32` | `uint32` |
| 8 | `int64` | `uint64` |

Write a type after a value to cast it. Narrowing keeps the low bits. Widening extends the sign of a signed value and fills with zeros for an unsigned value. Use matching integer types for arithmetic and comparisons. Addition, subtraction, and multiplication wrap at the operand width.

```sbpl
255 uint8 int8 print        ; -1
255 uint8 1 uint8 + print   ; 0
255 uint8 int64 1 + print   ; 256
-1 uint32 print             ; 4294967295
```

Integers and `float64` support arithmetic (`+`, `-`, `*`, `/`) and comparisons (`=`, `!=`, `<`, `<=`, `>`, `>=`). Integers also support remainder (`%`) and bitwise operations (`&`, `|`, `^`, `~`, `<<`, `>>`). A shift count can be an `int64` or have the same type as the value being shifted. Right shift keeps the sign of a signed value and fills with zeros for an unsigned one, so `-8 1 >>` is `-4`. Comparisons and logical operations (`!`, `&&`, `||`) return `0` or `1` as an `int64`.

`char` is a distinct one-byte type. String literals are null-terminated character arrays and evaluate to `ptr@char`. Pointers use the form `ptr@T` and can nest, as in `ptr@ptr@char`. Cast an opaque `ptr@any` to a concrete pointer type before dereferencing it. To convert a pointer or `float64` to a smaller integer, cast to `int64` first. [std/prelude.sbpl](std/prelude.sbpl) defines `bool` (`int64`), `string` (`ptr@char`), `true`, `false`, and `NULL`.

Common stack operators are `dup` (duplicate the top value), `drop` (discard it), `swap` (exchange the top two), `over` (copy the second value to the top), and `reach` (move the third value to the top). The built-in `print` prints an integer followed by a newline. The library provides other output functions.

### Bindings and memory

`let` consumes stack values and binds them to names. In the first line below, `x` gets `5` and `y` gets `6`. Another `let` can rebind a name.

```sbpl
5 6 let x y
x y + print       ; 11

10 let x
x print          ; 10
```

`var name T` reserves one object of type `T`. `declare name T count` reserves an array of `count` such objects. Referencing either name pushes its address (`ptr@T`). The count must be positive. It can be a compile-time postfix integer expression using `+`, `-`, `*`, `/`, and constants expanded by `define`.

`??` reads a value of the pointed-to type. `!!` takes an address followed by a value of that type and stores the value. Adding an `int64` to a typed pointer advances it by that many elements. Subtracting two pointers gives a distance in bytes.

```sbpl
include "prelude.sbpl"

declare fds int32 2
fds 1 + -1 int32 !!
fds 1 + ?? print      ; -1
fds 1 + fds - print   ; 4
sizeof(int32) print   ; 4
```

The standard prelude provides size constants such as `sizeof(int32)` and indexed helpers such as `int64??`, `int64$$`, `char??`, and `char$$`.

```sbpl
include "prelude.sbpl"

declare numbers int64 4
numbers 0 42 int64$$
numbers 0 int64?? print   ; 42
```

An array literal stores one or more values of the same type and pushes a pointer to the first element, then the element count. Inside a function the array is local, so its pointer cannot be returned.

```sbpl
include "prelude.sbpl"

[ 10 20 30 ] let xs n
xs 2 int64?? print   ; 30
n print              ; 3
```

### Structs

Declare a struct at the top level with a name and a type for each field.

```sbpl
struct Point in
    x int64
    y int64
end

var p Point
p Point.x 10 !!
p Point.y 20 !!
p Point.x ?? p Point.y ?? + print   ; 30
sizeof@Point print                  ; 16
```

`p` pushes a `ptr@Point`. The word `Point.x` consumes that pointer and pushes a `ptr@int64` to the field. Use `??` and `!!` to read and write individual fields. Whole structs cannot be loaded or stored on the stack. Functions take and return struct pointers such as `ptr@Point`.

`sizeof@Point` gives the size in bytes, including alignment padding. With `declare points Point 3`, `points 1 +` points to the second element. Structs can contain other structs inline. Recursive links must use pointers, as in `struct Node in value int64 next ptr@Node end`.

### Type aliases

`typealias` gives an existing type another name. The two names are interchangeable, and an alias must be declared at the top level before its first use.

```sbpl
typealias Count uint8
typealias Counts ptr@Count

300 Count print         ; 44
sizeof@Counts print     ; 8
```

### Functions and control flow

A function declares the types it consumes before `:` and the types it leaves on the stack after it. Either side can be empty.

```sbpl
include "stdio.sbpl"

func add_three int64 : int64 in
    3 +
end

func greet : in
    "Hello" puts
end

5 add_three print
greet
```

A function is invoked by writing its name. The type checker tracks stack types through operations, validates function inputs and outputs, and requires compatible stack effects across control-flow branches and loops.

At `then` or `do`, SBPL pops the top value to decide whether to enter the block. Zero is false and nonzero is true.

```sbpl
include "stdio.sbpl"

10 let n

while n 0 > do
    n print
    n 1 - let n
end

if n 0 = then
    "Finished" puts
else
    "Unexpected value" puts
end
```

Inside a loop, `break` leaves the innermost loop and `continue` starts its next iteration. Both must leave the stack as it was when the loop began.

### Function pointers

A function pointer lets you store a function or pass it to another function. Declare its signature at the top level with `functype`, using the same `inputs : outputs` form as `func` and ending with `end`.

```sbpl
functype Unary int64 : int64 end

func square int64 : int64 in
    dup *
end

func twice int64 ptr@Unary : int64 in
    let x f
    x f () f ()
end

3 Unary.square () print        ; 9
3 Unary.square twice print     ; 81
```

`Unary.square` pushes the address of `square` as a `ptr@Unary`. `()` pops a function pointer from the top of the stack and calls it with the values below. Put a space before `()`, because parentheses are allowed in names and `f()` is read as a single name.

Function pointers can be bound with `let`, stored in variables, arrays, and struct fields, and compared with `=` and `!=`. Load a stored pointer with `??` before calling it.

```sbpl
include "prelude.sbpl"

functype Unary int64 : int64 end

struct Shape in
    size int64
    area ptr@Unary
end

func square int64 : int64 in dup * end

var shape Shape
shape Shape.size 6 !!
shape Shape.area Unary.square !!

if shape Shape.area ?? NULL != then
    shape Shape.size ?? shape Shape.area ?? () print   ; 36
end
```

The type checker requires the function to match the signature when you take its address, and checks the arguments at each call. As in a direct call, a `ptr@any` input matches any pointer type. Outputs must match exactly. A `functype` can only be used through a pointer, and function pointers do not support arithmetic or access with `??` and `!!`.

Casting through `ptr@any` bypasses these checks. If the pointer is null or its function takes or returns a different number of values, the interpreter reports `invalid function pointer` and WebAssembly traps. Native programs do not check the pointer, so calling a null one crashes.

Function pointers do not capture bindings. Pass any extra data the function needs as an argument. They follow SBPL's own calling convention, so they cannot be used as Linux signal handlers. See [examples/map_filter.sbpl](examples/map_filter.sbpl) for mapping, filtering, and folding an array.

### Generics

Functions, structs, and function types can take type parameters, written after the name with `@`. The compiler makes a separate copy of a generic function for each set of types it is used with.

```sbpl
include "stdio.sbpl"

func max@T T T : T in
    let a b
    if a b > then a else b end
end

struct Pair@A@B in
    left A
    right B
end

func swap_pair@A@B ptr@Pair@A@B ptr@Pair@B@A : in
    let from to
    to Pair.left from Pair.right ?? !!
    to Pair.right from Pair.left ?? !!
end

3 9 max print               ; 9
-2.5 -7.5 max putf64        ; -2.5000000000
7 2 max@int64 print         ; 7

var p Pair@int64@float64
var q Pair@float64@int64
p Pair.left 5 !!
p q swap_pair
q Pair.right ?? print       ; 5
```

Type arguments are inferred from the stack. Write them after `@` when they cannot be, for example when a parameter appears only in the output. Inside the body, `T` works like any other type, including in casts (`0 T`), `ptr@T`, and `sizeof@T`. Types nest without brackets, because each one takes as many arguments as it declares: `Pair@Pair@char@int8@string` is a pair whose left side is a `Pair@char@int8`.

A reference to a function takes the type arguments of a generic `functype` from the function's signature. If the function is generic too, write its type arguments, as in `Mapper.negate@int64`.

```sbpl
functype Mapper@A@B A : B end

func apply@A@B A ptr@Mapper@A@B : B in () end

func half int64 : float64 in float64 2.0 / end

5 Mapper.half apply 2.5 = print   ; 1
```

Generic structs and function types must be declared before their first use. A type parameter can stand for a struct only behind a pointer, except in struct fields. The body of a generic function is checked when it is used, and errors in it also show the call that led there. A function or type can have up to eight type parameters.

### Includes and definitions

`include "file.sbpl"` inserts another source file during lexing, and repeated includes of the same resolved file are skipped. `define NAME replacement` creates a textual macro expanded by the lexer. Definitions can refer to other definitions.

```sbpl
define SIZE 8
define DOUBLE dup +

SIZE DOUBLE print   ; 16
```

The standard library uses these preprocessing directives for constants and short utility expressions.

## Standard library

The standard library is written in SBPL. `include` looks first in the directory of the including file, then in [std/](std/) next to the compiler executable. Modules include their own dependencies, so `include "stdio.sbpl"` also loads `string.sbpl` and `prelude.sbpl`.

| Module | Contents |
| --- | --- |
| [`linux.sbpl`](std/linux.sbpl) | Linux x86-64 system call numbers (`SYS_*`) and wrappers (`sys_*`). |
| [`prelude.sbpl`](std/prelude.sbpl) | Common aliases and constants, typed memory access, character predicates, process and time helpers. |
| [`string.sbpl`](std/string.sbpl) | Memory and string operations, character classes, case conversion, searching, copying, and integer conversion with `stoi`, `try_stoi`, and `itos`. |
| [`stdio.sbpl`](std/stdio.sbpl) | Character, line, and byte I/O, plus printing integers, floats, and strings. |
| [`assert.sbpl`](std/assert.sbpl) | Runtime checks with `assert` and `assert_msg`. |
| [`malloc.sbpl`](std/malloc.sbpl) | `malloc`, `calloc`, `realloc`, `free`, and heap inspection with `malloc_validate` and `malloc_stats`. |
| [`buffer.sbpl`](std/buffer.sbpl) | Growable byte buffers with a trailing null byte. |
| [`array.sbpl`](std/array.sbpl) | Growable typed arrays (`Array@T`) with bounds-checked access, `arraymap`, `arrayfilter`, and `arrayfold`. |
| [`math.sbpl`](std/math.sbpl) | Mathematical constants and functions, including trigonometry, powers, and logarithms. |
| [`random.sbpl`](std/random.sbpl) | Seeded pseudorandom integers and floating-point values. |
| [`extras/bigint.sbpl`](std/extras/bigint.sbpl) | Signed arbitrary-precision integers, decimal input and output, arithmetic, and comparisons. |
| [`extras/complex.sbpl`](std/extras/complex.sbpl) | Complex numbers, arithmetic, conjugates, magnitudes, and exponentials. |
| [`extras/linalg.sbpl`](std/extras/linalg.sbpl) | Matrices, including products, determinants, inverses, linear systems, QR decomposition, and symmetric eigenvalues. |

### Linux system calls

Use a wrapper such as `sys_write` or pass the system call number followed by its arguments to `__syscall0__` through `__syscall6__`. The built-ins return the raw `int64` result. Some wrappers, such as `sys_mmap`, cast it to `ptr@any`. Native availability depends on the Linux kernel. The interpreter and WebAssembly implement a subset and return `-38` (`-ENOSYS`) for unsupported calls.

Use fixed-width fields to match Linux data structures. For example, `sys_poll` expects a pointer to an array of records with this layout.

```sbpl
struct PollFd in
    fd int32
    events int16
    revents int16
end

sizeof@PollFd print   ; 8
```

### Assertions

Use `assert` to check a condition or `assert_msg` to explain a failure. Both consume their arguments and leave earlier stack values untouched. A nonzero condition succeeds silently. On zero, the assertion writes `error: assertion failed` to standard error, appends the supplied message if present, and exits with status 1. Assertions still run with `--unsafe`.

```sbpl
include "assert.sbpl"

2 3 + 5 = assert
42 let size
size 0 > "size must be positive" assert_msg
```

### Integer conversion

Use `try_stoi` when you want to handle invalid input. It leaves the integer followed by a success flag on the stack. Malformed or out-of-range input produces `0 false`. The simpler `stoi` reports the error and exits.

```sbpl
include "string.sbpl"

"42" try_stoi let value ok
if ok then value print end
```

### Reading input

`getc` reads one character from a file descriptor. `getchar` reads from standard input. Both return `'\0'` on EOF or a read error.

`fd buf capacity fgets` reads up to one line. A positive capacity includes space for the null terminator. The returned length excludes the newline. If the buffer fills, the remaining input stays available for the next read. `buf capacity gets` reads from standard input, discards the rest of a truncated line, and leaves no result on the stack.

### Extras

Include modules in [std/extras/](std/extras/) with the `extras/` prefix.

Use `bigint_parse` for a decimal string or `bigint_set` for an `int64`. The arithmetic aliases `b+`, `b-`, `b*`, and `b/` take two inputs followed by a destination, which can be either input. The comparisons `b=`, `b!=`, `b<`, `b<=`, `b>`, and `b>=` take two inputs and return a boolean. Use `bigint_clear` to release the digits of a `var` and `bigintfree` to release a heap value allocated by `bigint`.

```sbpl
include "extras/bigint.sbpl"

var n BigInt
"99999999999999999999" n bigint_parse
1 bigint let one
n one n b+
if n one b> then n putbigint end   ; 100000000000000000000
n bigint_clear
one bigintfree
```

Use `complex_set` to set the real and imaginary parts of an existing `Complex` value. The `complex` function allocates a new value on the heap and returns `NULL` on failure. Release a heap-allocated value with `free`.

```sbpl
include "extras/complex.sbpl"
include "assert.sbpl"

var z Complex
3.0 4.0 z complex_set
z cabs 5.0 = "expected magnitude 5" assert_msg
```

`mat` builds a matrix from an array literal and its dimensions, listed row by row. Functions ending in `_new`, such as `matmul_new`, allocate their result, while `matmul` writes to a matrix you pass in. Release matrices with `free`.

```sbpl
include "extras/linalg.sbpl"

[ 1.0 2.0 3.0 4.0 ] 2 2 mat let a
[ 5.0 6.0 ] 2 1 mat let b

a b matmul_new let product
product putmat   ; 17 and 39
```

## Tests

The suite runs `build/stage2` and checks its output against expected results stored in this repository. With Python 3 installed, run the following commands from the repository root.

```sh
python3 -m pip install -r requirements-dev.txt
make test
```

Use `python3 -m pytest -m native`, `python3 -m pytest -m interpreter`, or `python3 -m pytest -m wasm` to run one backend, or `python3 -m pytest -k struct` to focus on structs.

| Fixture directory | Backends | Expected result |
| --- | --- | --- |
| `tests/shared/` | Native, interpreter, and Wasm when `wat2wasm` and Wasmtime are available | Exact stdout in a matching `.txt` file |
| `tests/errors/lexer/`, `tests/errors/parser/`, `tests/errors/typecheck/`, `tests/errors/runtime/` | Interpreter | Exact diagnostic in a matching `.err` file and optional stdout in a `.txt` file |

To add a case, place a `.sbpl` program and its expected result in the same directory with the same base name. For checks that produce no output, use assertions and an empty `.txt` file as in [the allocator test](tests/shared/allocator.sbpl). In `.err` files, omit the filename and start with the line and column. Include any additional diagnostic lines.

Run `python3 -m pytest --update-golden` to regenerate shared `.txt` files from the interpreter. The native tests compare their output against those files. The command leaves `.err` files unchanged. Review the changes before committing.
