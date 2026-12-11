---
name: evo-python-to-scala-tokenizer
description: "Translate a Python tokenizer/data-prep module into idiomatic Scala 2.13 and validate the result. Use when asked to port Python to Scala, produce a .scala deliverable that must compile with Scala 2.13, or verify a Scala translation compiles and passes its spec. Provides the Python-to-Scala idiom mapping, the required API surface, and a runnable end-to-end validation entry point (static checks + sbt test)."
---

# Python -> Scala Tokenizer Translation

Translate a Python module (e.g. a `Tokenizer.py` data-prep module) into
**idiomatic Scala 2.13** and validate that the result compiles and behaves
identically. The deliverable is a single `.scala` file (default
`/root/Tokenizer.scala`) in `package tokenizer`.

This is NOT a word-for-word translation. A proficient Scala developer expects
the type system, collections, error handling, and naming to be re-expressed in
Scala's own terms. The procedure below is reusable: it derives the required API
surface from the supplied Python source and (when present) the supplied spec,
then validates the produced file.

## Core idiom mapping (Python -> Scala 2.13)

| Python | Idiomatic Scala 2.13 |
|---|---|
| `enum.Enum` (string values) | `sealed trait` + `case object`s, each with a `value` field; companion with `values: Seq` and `fromString(s): Option[...]` |
| `Union[A, B, ...]` / `isinstance` dispatch | `sealed trait` ADT with `case class` variants + exhaustive `match` |
| `Optional[T]` / `None` checks | `Option[T]` (`Some`/`None`, `map`/`flatMap`/`getOrElse`); never use `null` in public APIs |
| `Protocol` (structural typing) | **type class**: `trait Tokenizable[A] { def toToken(a: A): String }` + companion with implicit instances and an `implicit class` syntax extension (`a.toToken`) |
| `TypeVar` covariant / contravariant / invariant | `class C[+A]` / `class C[-A]` / `class C[A]` (variance enforced by the compiler) |
| `@dataclass(frozen=True)` | `case class` (immutable, auto `copy`) |
| mutable default arg (anti-pattern) | immutable default parameter (`Map.empty`, `List.empty`) — eliminates the shared-state bug |
| `dict` / `list` / `set` | immutable `Map` / `List` / `Set` / `Vector` by default; `scala.collection.mutable` only where mutation is genuinely required (batches, builders, registries) |
| `datetime`/`date` + `strftime` | `java.time.LocalDateTime`/`LocalDate` + `DateTimeFormatter.ofPattern` |
| `Decimal` | `BigDecimal` (`setScale(p, RoundingMode.HALF_UP)`) |
| `json.dumps` | **Circe** `Json`; `noSpaces` / `spaces2`; `parse` returns `Either[ParsingFailure, Json]` |
| exceptions for control flow | `Option` / `Either` / `Try`; throw only for genuinely exceptional cases (e.g. builder validation) |
| `snake_case` methods/vars | `camelCase` (`tokenize_batch` -> `tokenizeBatch`, `with_metadata` -> `withMetadata`, `to_token` -> `toToken`) |
| `class`/`object` names | `PascalCase` |
| docstrings | Scaladoc `/** ... */` with `@param`/`@return`/`@throws` |
| `__len__` / `__hash__` | `length` / case-class `equals`+`hashCode` |

## Required API surface (derive from the Python source at runtime)

The Python source defines the contract. The Scala translation must expose, at
minimum, these names (verify against the actual file — do not hard-code when
the source differs): `TokenType`, `Token` (with `withMetadata`),
`BaseTokenizer` (with `tokenize` + `tokenizeBatch`), `StringTokenizer`,
`NumericTokenizer`, `TemporalTokenizer`, `UniversalTokenizer`,
`WhitespaceTokenizer`, `TokenizerBuilder`, plus the supporting ADTs and type
classes the Python module implies (`Tokenizable`, `HasLength`, `StrOrBytes`,
`NumericValue`, `TemporalValue`, `TokenizableValue`, `TokenContainer[+A]`,
`TokenSink[-A]`, `BivariantHandler[A]`, `TokenRegistry[A]`, `TokenFunctor`,
`TokenMonad`, `MutableTokenBatch`, `JsonTokenizer`).

Key behavioural invariants to preserve (check against the spec, not memory):
- `Token(value, tokenType, metadata=Map.empty)`; `withMetadata(k -> v, ...)`
  returns a **new** instance preserving existing metadata.
- `TokenContainer.getAll: Vector`, `mapTokens`, `size`; covariance must compile.
- `TokenSink.drain()` returns received items then empties the sink.
- `NumericTokenizer` formats `Double`/`Float`/`BigDecimal` to `precision`
  decimal places; `Int`/`Long` as-is; metadata `original_type` = the Scala type
  name (`"Int"`, `"Double"`, `"BigDecimal"`, ...).
- `TemporalTokenizer` defaults to ISO `yyyy-MM-dd'T'HH:mm:ss` for
  `LocalDateTime` and `yyyy-MM-dd` for `LocalDate`; a custom `formatStr`
  overrides both.
- `UniversalTokenizer` dispatches via `match` on a `TokenizableValue` ADT and
  exposes convenience overloads for `String`/`Int`/`Double`/`LocalDateTime`/
  `LocalDate` plus `tokenizeNull`.
- `WhitespaceTokenizer(text)` splits on whitespace, applies
  strip-punctuation -> lowercase -> min-length filter -> max-length truncate,
  and records `position`/`original` metadata.
- `TokenizerBuilder[A]` is fluent (`withNormalizer`/`withValidator`/
  `withMetadata`) and `build()` returns `A => Token`; a failing validator
  throws `IllegalArgumentException`.
- `JsonTokenizer` uses Circe; `tokenizeString` returns `Either` (Left on bad
  JSON); `tokenizePath` walks dotted keys and numeric array indices.

## Workflow

1. **Read the Python source fully** and (if present) the Scala spec. The spec
   is the authoritative statement of the expected API and behaviour.
2. **Write the Scala file directly** (never generate it from Python strings /
   f-templates — escaping of `"\\s+"`, quotes, and braces is error-prone).
   Keep it in `package tokenizer`, 2-space indent, Scaladoc on public APIs,
   immutable collections by default.
3. **Validate** with the end-to-end entry point below: static invariants, then
   compile + run the spec via sbt in a scratch project (circe + scalatest,
   Scala 2.13).
4. **Fix in the source**, re-run, until `All tests passed`.

## Runnable end-to-end example

This is the first thing a fresh agent should run. It locates the deliverable,
statically validates it, and (when a spec + build files exist) compiles and runs
the full sbt suite. It imports the helpers via `sys.path` (the skill directory
is hyphenated, so it is NOT a Python package).

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-python-to-scala-tokenizer/scripts")
import utils

# 1) Locate the deliverable and the validation inputs (all supplied by the task).
deliverable = utils.find_deliverable("/root", "Tokenizer.scala")
spec = "/root/localtest/src/test/scala/tokenizer/Tokenizertest.scala"
build_sbt = "/root/build.sbt"
build_properties = "/root/localtest/project/build.properties"

# 2) Static invariants only (fast, no JVM).
static_report = utils.validate_scala_source(deliverable)
print("static ok:", static_report["ok"])
print("missing:", static_report["missing_identifiers"],
      static_report["missing_types"], static_report["missing_markers"])

# 3) Full end-to-end: static + sbt compile/test in a scratch project.
report = utils.end_to_end_validate(
    deliverable=deliverable,
    spec=spec,
    build_sbt=build_sbt,
    build_properties=build_properties,
    out_dir="/root/validate",
)
print("end-to-end ok:", report["ok"])
if not report["ok"] and report.get("sbt"):
    print(report["sbt"]["output"][-4000:])
```

## Validation entry point (CLI)

Static-validate a single file and print a JSON report (exit 0 only if all
instruction-level invariants hold):

```bash
python3 /app/environment/skills/evo-python-to-scala-tokenizer/scripts/utils.py \
  /root/Tokenizer.scala
```

## Notes

- Do not read the task's reference/background documents at runtime; this skill
  compiles the public concepts into a deterministic procedure.
- The scratch sbt project is disposable; the real deliverable is the single
  `.scala` file. Never edit the deliverable to satisfy a test — fix the logic
  and regenerate.
- If the sbt run is slow, remember the first invocation downloads dependencies;
  subsequent runs are fast. Keep each command under the timeout budget.
