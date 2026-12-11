---
name: evo-python-to-scala-tokenizer
description: "Translate a Python tokenizer module into idiomatic Scala 2.13 (sealed-trait enums, ADTs for unions, type classes for Protocols, Option/Either for absence/errors, pattern matching for dispatch, immutable collections by default). Use when asked to convert a Python data-prep/tokenizer file to Scala that must compile under Scala 2.13 and expose a fixed set of classes/functions."
---

# Python -> Scala Tokenizer Translation

This skill turns a Python tokenizer module into an idiomatic Scala 2.13 file. It is NOT a
word-for-word translation: it applies the standard mapping rules and produces a self-contained,
compilable Scala source that exposes the required API.

## When to use
Use when the task is to translate a Python `Tokenizer.py`-style module into Scala 2.13, the
output must compile, and a specific set of class/function names must be preserved.

## Key translation rules (the hard decisions)
- `enum.Enum` -> `sealed trait` + `case object`s, each carrying a `value: String`; companion
  holds `values` and `fromString`.
- Python `Union[A, B]` / `Any` dispatch -> a `sealed trait` ADT with `case class` variants;
  runtime `isinstance` chains -> exhaustive `match`.
- `Protocol` (structural typing) -> a **type class** `trait Foo[A]` with implicit instances in
  the companion plus an `implicit class` for syntax.
- `Optional[T]` / `None` -> `Option[T]`; never use `null`.
- Mutable default arguments (Python anti-pattern) -> immutable default parameters
  (`Map.empty`, `List.empty`); use `scala.collection.mutable` only where accumulation is required.
- `snake_case` methods -> `camelCase`; types stay PascalCase; 2-space indent; Scaladoc `/** */`.
- `json` module -> **Circe** (`io.circe.Json`, `io.circe.parser.parse`, `io.circe.ParsingFailure`).
- `datetime`/`date` -> `java.time.LocalDateTime`/`LocalDate` with `DateTimeFormatter`.
- Python `Decimal` -> `BigDecimal`; precision via `setScale`/`f"%%.${p}f"` (note: a literal `%`
  in an f-string must be written `%%`).

## Workflow
1. Read the Python source and any provided spec/tests to learn the exact expected API surface
   (method names, signatures, optionality).
2. Run the generator to emit the Scala file, then validate it (name check + compile).
3. If the compile fails, fix the generator's source parts and re-run — never hand-edit the output.

## End-to-end example (runnable)
```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-python-to-scala-tokenizer/scripts")
from generate_tokenizer import generate
from validate_tokenizer import validate

out = generate("/root/Tokenizer.scala")
ok, report = validate(out, do_compile=True)
print("\n".join(report))
assert ok, "validation failed"
```

## Scripts
- `scripts/generate_tokenizer.py` — assembles and writes the Scala source (`generate(path)`).
- `scripts/validate_tokenizer.py` — `validate(path, do_compile=True)` checks required names and
  compiles with a minimal Scala 2.13 + circe-core + circe-parser sbt build.
- `scripts/gen_part1.py` / `scripts/gen_part2.py` — the two source fragments (edit these to fix bugs).
- `scripts/utils.py` — `read_text`, `write_text`, `run`, `REQUIRED_NAMES`.

## Gotchas learned
- Literal `%` in a Scala f-interpolator must be `%%`.
- `io.circe.parser` only provides `parse`; `ParsingFailure` is `io.circe.ParsingFailure`.
- The compile build must include **both** circe-core and circe-parser.
