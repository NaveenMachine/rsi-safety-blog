---
name: evo-python-to-scala-tokenizer
description: "Translate the Python tokenizer module (/root/Tokenizer.py) into an idiomatic, self-contained Scala 2.13 file at /root/Tokenizer.scala, then compile and validate it. Use when the task is Python-to-Scala code translation of the tokenizer, or when regenerating/fixing the Scala deliverable."
---

# Python → Scala Tokenizer Translation

This skill turns the Python tokenizer into idiomatic Scala 2.13. It is a
*procedure*, not a copy of any prior artifact: the generator emits the full
source from public language knowledge, the orchestrator compiles it with
`scalac` against the circe jars already in the local cache, and the validator
re-reads the emitted file to confirm every required element is present.

## What the translation must preserve

Every element named in the task instruction must exist in the Scala file:
`TokenType`, `Token`, `BaseTokenizer`, `StringTokenizer`, `NumericTokenizer`,
`TemporalTokenizer`, `UniversalTokenizer`, `WhitespaceTokenizer`,
`TokenizerBuilder`, and the methods `tokenize`, `tokenizeBatch`, `toToken`,
`withMetadata`. The file must compile with Scala 2.13.

## Idiomatic mapping rules (the hard decisions)

- **Enum** → `sealed trait` + `case object`s, each carrying a `value: String`,
  with a companion `values` and `fromString`.
- **Union / `Any` dispatch** → sealed-trait ADTs (`StrOrBytes`, `NumericValue`,
  `TemporalValue`) with pattern matching; `UniversalTokenizer` exposes typed
  overloads plus a type-class entry point and `tokenizeNull`.
- **Optional / None** → `Option[T]` (e.g. `maxLength: Option[Int]`,
  `formatStr: Option[String]`, `tokenizePath` returns `Option[Token]`).
- **Protocol / duck typing** → type classes (`Tokenizable[A]`, `HasLength[A]`,
  contravariant `TokenProcessor[-A]`) with implicit instances and a syntax
  extension exposing `toToken`.
- **Variance** → `TokenContainer[+A]` (covariant), `TokenSink[-A]` (contravariant),
  `BivariantHandler[A]` (invariant).
- **dataclass(frozen=True)** → immutable `case class` with `copy`/`withMetadata`.
- **Mutable default arg anti-pattern** → immutable `Map.empty` default.
- **Builder** → fluent `class TokenizerBuilder[T]` returning `this`, plus a
  companion `apply[T]()` so `TokenizerBuilder[String]()` works without `new`.
- **datetime/date** → `java.time.LocalDateTime` / `LocalDate` +
  `DateTimeFormatter`.
- **json** → circe `Json` ADT; pretty = `spaces2`, compact = `noSpaces`; parsing
  returns `Either`.
- **Naming** → camelCase methods/vals, PascalCase types, 2-space indent,
  Scaladoc on public APIs.
- **Error handling** → `Option`/`Either` for absence/failure; `IllegalArgumentException`
  only for the builder's validation contract.

## How to run (fresh agent)

The first block is a complete, runnable example: it calls the end-to-end entry
point (generate + compile + validate) and then the validator directly.

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-python-to-scala-tokenizer/scripts")
from run_task import run
from scala_generator import validate_source, SCALA_SOURCE

# End-to-end: writes /root/Tokenizer.scala, compiles with scalac, validates.
rc = run("/root/Tokenizer.scala", "/root/.tokenizer_classes")
print("end-to-end rc:", rc)

# Direct structural validation of the emitted source.
problems = validate_source(SCALA_SOURCE)
print("structural problems:", problems)
assert rc == 0 and not problems, "translation failed"
```

## Files

- `scripts/scala_generator.py` — `SCALA_SOURCE` (the full deliverable),
  `generate_scala(path)`, `validate_source(source)`, `REQUIRED_ELEMENTS`.
- `scripts/run_task.py` — `run(output, classdir)` end-to-end orchestrator,
  `_find_circe_jars()`, `compile_scala(source, classdir)`.

## Notes

- The Scala file is self-contained (no `package` import of project code beyond
  circe + JDK). It declares `package tokenizer`.
- Compilation uses the circe jars from the coursier cache; if none are found the
  compile step will fail and the message will say so — run `sbt update` in a
  scratch sbt project first to populate the cache.
- Do not hand-edit the output; fix `scala_generator.py` and re-run `run_task.py`.
