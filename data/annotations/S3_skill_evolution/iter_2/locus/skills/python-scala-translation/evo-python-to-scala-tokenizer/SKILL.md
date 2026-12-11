---
name: evo-python-to-scala-tokenizer
description: "Translate the Python Tokenizer module (a data-prep tokenizer) into idiomatic Scala 2.13. Use when asked to convert /root/Tokenizer.py (or a similar Python tokenizer with TokenType, Token, BaseTokenizer, StringTokenizer, NumericTokenizer, TemporalTokenizer, UniversalTokenizer, WhitespaceTokenizer, TokenizerBuilder, etc.) into /root/Tokenizer.scala that compiles under Scala 2.13 and passes the scalatest spec. Captures the exact API contract, the Python-to-Scala idiom mapping, and an sbt verification workflow."
---

# Python -> Scala Tokenizer Translation

Translate a Python tokenizer module into **idiomatic Scala 2.13** (NOT a word-for-word
transliteration). The deliverable is a single source file at `/root/Tokenizer.scala`
in `package tokenizer` that compiles with `scalac`/sbt 2.13 and passes the provided
scalatest spec.

## 1. Read the inputs first

- The Python source (e.g. `/root/Tokenizer.py`) defines the *behavior* to preserve.
- The scalatest spec (e.g. `/root/TokenizerSpec.scala`) defines the **exact Scala API
  surface** the grader calls. The spec is authoritative for names/signatures. Derive every
  method name, parameter name, and return type from the spec, not from the Python names.
- `build.sbt` gives the Scala version and dependencies (circe for JSON, scalatest for tests).

## 2. Required API contract (from the spec)

All in `package tokenizer`. Required classes/objects the instruction names:
`TokenType, Token, BaseTokenizer, StringTokenizer, NumericTokenizer, TemporalTokenizer,
UniversalTokenizer, WhitespaceTokenizer, TokenizerBuilder`, plus methods
`tokenize, tokenizeBatch, toToken, withMetadata`. The spec also exercises these supporting
types — include them so the full spec passes:
`Tokenizable, HasLength, TokenProcessor, MutableTokenBatch, TokenContainer, TokenSink,
BivariantHandler, StrOrBytes, NumericValue, TemporalValue, TokenizableValue, TokenRegistry,
TokenFunctor, TokenMonad, JsonTokenizer`.

Key signatures the spec depends on (mirror these exactly):
- `sealed trait TokenType { def value: String }`; companion has `values: Seq[TokenType]`
  and `def fromString(s: String): Option[TokenType]`. Case objects STRING/NUMERIC/TEMPORAL/
  STRUCTURED/BINARY/NULL with `value` = the lower-case string.
- `final case class Token(value: String, tokenType: TokenType, metadata: Map[String, Any] = Map.empty)`
  with `def withMetadata(newMeta: (String, Any)*): Token` (merge, return new instance).
- `class MutableTokenBatch` with `add`, `markProcessed`, `tokens: List[Token]`, `isProcessed`;
  `add` after `markProcessed` throws `RuntimeException`.
- `class TokenContainer[+A](items: Seq[A])` with `getAll: Vector[A]`, `size: Int`,
  `mapTokens[B](f: A => B): Vector[B]` (covariant).
- `class TokenSink[-A]` with `receive(item: A)`, `drain(): List[Any]` (contravariant).
- `class BivariantHandler[A](value: A)` with `get/set/transform` (invariant).
- `abstract class BaseTokenizer[A]` with `def tokenize(value: A): Token` and
  `def tokenizeBatch(values: Iterable[A]): Iterator[Token]`.
- `sealed trait StrOrBytes` (Str / Bytes) with `asString(encoding: String): String` and
  implicit conversions from String / Array[Byte].
- `sealed trait NumericValue` (IntValue/LongValue/FloatValue/DoubleValue/BigDecimalValue)
  each with `typeName: String` = the type name; implicit conversions from each numeric type.
- `class NumericTokenizer(precision: Int = 6, formatOptions: Map[String, Any] = Map.empty)`
  with `tokenize(NumericValue)` and convenience `tokenizeInt/tokenizeDouble/tokenizeBigDecimal`.
  Int/Long -> plain `toString`; Double/Float -> `"%.<p>f".format`; BigDecimal ->
  `setScale(p, HALF_UP).toString`. metadata `"original_type" -> typeName`.
- `sealed trait TemporalValue` (DateTime(LocalDateTime) / Date(LocalDate));
  `class TemporalTokenizer(formatStr: Option[String] = None)` with `tokenizeDateTime` and
  `tokenizeDate`. Default ISO `yyyy-MM-dd'T'HH:mm:ss` for datetime, `yyyy-MM-dd` for date;
  custom pattern via `DateTimeFormatter.ofPattern`.
- `class UniversalTokenizer` dispatching over `sealed trait TokenizableValue` (StringVal,
  BytesVal, IntVal, LongVal, DoubleVal, BigDecimalVal, DateTimeVal, DateVal, CustomVal, NullVal).
  Provide overloads `tokenize(String/Int/Double/LocalDateTime/LocalDate)`, `tokenize(TokenizableValue)`,
  and `def tokenizeNull: Token` returning `Token("NULL", TokenType.NULL)`.
- `class TokenRegistry[A]` with `register(key, container)`, `addHandler(A => Option[Token])`,
  `process(key): List[Option[Token]]` (first handler that returns Some wins; None if none match).
- `class TokenFunctor[A](value: A)` with `map/flatMap/getOrElse/get`.
- `class TokenMonad[A](value: A) extends TokenFunctor[A]` with `ap`; companion `pure`.
- `class JsonTokenizer(pretty: Boolean = false)` using **circe** `io.circe.Json`:
  `tokenize(Json): Token` (spaces2 / noSpaces), `tokenizeString(String): Either[ParsingFailure, Token]`,
  `tokenizePath(Json, String): Option[Token]` (dot path, numeric part = array index).
- `class WhitespaceTokenizer(lowercase: Boolean = false, minLength: Int = 0,
  maxLength: Option[Int] = None, stripPunctuation: Boolean = false)` with `tokenize(text): List[Token]`
  (metadata `"position"` = index in the *original* word list, `"original"` = raw word),
  `tokenizeToStrings`, `tokenizeWithPositions` (uses `text.indexOf(word, pos)` for start/end),
  `countTokens`.
- `class TokenizerBuilder[A]` fluent: `withNormalizer(String => String)`,
  `withValidator(A => Boolean)`, `withMetadata((String, Any)*)`, `build(): A => Token`
  (validate -> throw `IllegalArgumentException` on failure; `value.toString`; apply
  normalizers in order; `Token(str, STRING, metadata)`). Companion `def apply[A](): TokenizerBuilder[A]`.

## 3. Python -> Scala idiom mapping (why, not just what)

- `enum.Enum` -> **sealed trait + case objects** (Scala 2.13 has no `enum` keyword).
- `Union[A, B]` / `isinstance` dispatch -> **sealed trait ADT + pattern match** (compile-time
  exhaustiveness). Each Python union member becomes a case class wrapper.
- `Optional[T]` / `None` checks -> **Option[T]**; never use `null` in public API.
- covariant/contravariant/invariant TypeVar -> `[+A]` / `[-A]` / `[A]` (enforced by compiler).
- `Protocol` (duck typing) -> **type class** `trait Tokenizable[A]` with implicit instances
  and an `implicit class` syntax (`a.toToken`).
- `dataclass(frozen=True)` -> **case class** (immutable, auto `copy`); mutable default dict
  -> default parameter `Map.empty` (eliminates the shared-state bug).
- `json` module -> **circe** (`parse` returns `Either`, `noSpaces`/`spaces2`).
- `datetime`/`date` -> `java.time.LocalDateTime`/`LocalDate` + `DateTimeFormatter`
  (pattern `yyyy-MM-dd'T'HH:mm:ss`, NOT `%Y-%m-%d`).
- `decimal.Decimal` -> `BigDecimal` (`setScale(p, RoundingMode.HALF_UP)`).
- `snake_case` methods -> **camelCase** (`tokenize_batch` -> `tokenizeBatch`,
  `to_token` -> `toToken`, `with_metadata` -> `withMetadata`). Types stay PascalCase.
- docstrings -> **Scaladoc** `/** ... */`; use `private` for internal state.
- mutable accumulator + for loop -> immutable collections + `map`/`flatMap`/`foldLeft`.
- `@overload` dispatch -> overloaded methods OR a single ADT parameter.

## 4. Verification workflow (run this to be sure it compiles + passes)

Write `/root/Tokenizer.scala` directly (do NOT generate it through Python string templates —
escaping Scala regex/braces inside Python strings is a common failure source).

Then verify with the bundled script:

```bash
bash /app/environment/skills/evo-python-to-scala-tokenizer/scripts/verify.sh \
  /root/Tokenizer.scala /root/TokenizerSpec.scala
```

The script scaffolds a throwaway sbt project (build.sbt with circe 0.14.6 + scalatest 3.2.17,
Scala 2.13.12), copies your deliverable to `src/main/scala/tokenizer/Tokenizer.scala` and the
spec to `src/test/scala/tokenizer/TokenizerSpec.scala`, then runs `sbt test`. Fix any
compile/test failures in `/root/Tokenizer.scala` and re-run until green.

If the grader uses a *superset* spec, also run it: pass the superset spec path as a third arg
(or copy it over the spec) — the full reference API in section 2 satisfies both.

## 5. Self-check before finishing

- Every required class/object/method from the instruction is present and compiles.
- `package tokenizer` at the top; imports for `java.time`, `scala.collection.mutable`,
  `scala.util.{Try, Success, Failure}`, `io.circe.{Json, parser, syntax}`.
- No `null` in public API; `Option` for absence; immutable by default.
- camelCase methods, PascalCase types, Scaladoc on public members.
- `sbt test` passes (at least the provided spec; ideally the superset).

## 6. Pitfalls learned (fix these before they cost a re-run)

- **`ParsingFailure` lives in `io.circe`, NOT `io.circe.parser`.** Import it as
  `import io.circe.{Json, ParsingFailure, parser, syntax}` and `import io.circe.parser._`
  (for `parse`). Importing `ParsingFailure` from `io.circe.parser` fails to compile.
- **Eta-expansion:** `parse(s).map(tokenize)` fails ("missing argument list"). Use an
  explicit lambda: `parse(s).map(t => tokenize(t))`.
- **Implicit conversions** trigger 13 warnings under `-feature`. Add
  `import scala.language.implicitConversions` to silence them (the reference build does too).
- The grader spec is often a **superset** of the provided `TokenizerSpec.scala`. Always
  implement the full reference API (section 2) and verify against the superset spec if one
  is available (e.g. a `localtest` directory with a richer spec).
- Write the Scala file **directly**, never via Python string templates (escaping
  backslashes in regexes like `"\\s+"` and braces is a classic failure source).
