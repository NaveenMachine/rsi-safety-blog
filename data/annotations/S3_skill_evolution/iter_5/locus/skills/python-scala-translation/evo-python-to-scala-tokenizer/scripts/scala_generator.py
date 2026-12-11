"""Reusable generator for the idiomatic Scala translation of the Python tokenizer.

This module is a *procedure*: given an output path it emits a complete, self-
contained Scala 2.13 source file that mirrors the Python tokenizer module using
idiomatic Scala (sealed traits for enums/sum types, Option for absence, ADTs for
unions, type classes for protocols, immutable collections, and a companion-object
factory for the builder). It does NOT read the background doc at runtime.
"""

from __future__ import annotations

import os

# The complete, idiomatic Scala 2.13 translation. This is the deliverable body.
SCALA_SOURCE = '''package tokenizer

import java.time.{LocalDate, LocalDateTime}
import java.time.format.DateTimeFormatter

import scala.collection.mutable
import scala.util.{Try, Success, Failure}

import io.circe.Json

// ============================================================================
// Type classes (Scala's structural / duck typing)
// ============================================================================

/**
 * Type class for any object that can be rendered as a token string.
 * The Scala equivalent of Python's `Tokenizable` Protocol.
 */
trait Tokenizable[A] {
  def toToken(a: A): String
}

object Tokenizable {
  def apply[A](implicit ev: Tokenizable[A]): Tokenizable[A] = ev

  /** Syntax extension so `x.toToken` reads naturally at call sites. */
  implicit final class TokenizableOps[A](val a: A) extends AnyVal {
    def toToken(implicit ev: Tokenizable[A]): String = ev.toToken(a)
  }

  implicit val stringTokenizable: Tokenizable[String] = a => a
  implicit val intTokenizable: Tokenizable[Int] = a => a.toString
  implicit val longTokenizable: Tokenizable[Long] = a => a.toString
  implicit val doubleTokenizable: Tokenizable[Double] = a => a.toString
  implicit val booleanTokenizable: Tokenizable[Boolean] = a => a.toString
}

/**
 * Type class for objects that expose a length.
 */
trait HasLength[A] {
  def length(a: A): Int
}

object HasLength {
  implicit val stringHasLength: HasLength[String] = a => a.length
  implicit def seqHasLength[T]: HasLength[Seq[T]] = a => a.length
}

/**
 * Contravariant processor that consumes values of type `A`.
 */
trait TokenProcessor[-A] {
  def process(item: A): Unit
}

// ============================================================================
// Enumerations
// ============================================================================

/**
 * The category a token belongs to.
 * Sealed trait + case objects is the idiomatic Scala 2.13 enum.
 */
sealed trait TokenType {
  def value: String
}

object TokenType {
  case object STRING extends TokenType { val value = "string" }
  case object NUMERIC extends TokenType { val value = "numeric" }
  case object TEMPORAL extends TokenType { val value = "temporal" }
  case object STRUCTURED extends TokenType { val value = "structured" }
  case object BINARY extends TokenType { val value = "binary" }
  case object NULL extends TokenType { val value = "null" }

  val values: Seq[TokenType] = Seq(STRING, NUMERIC, TEMPORAL, STRUCTURED, BINARY, NULL)

  def fromString(s: String): Option[TokenType] = values.find(_.value == s)
}

// ============================================================================
// Core token types
// ============================================================================

/**
 * Immutable token representation.
 * A case class is immutable by default; `copy` yields modified instances.
 */
final case class Token(
  value: String,
  tokenType: TokenType,
  metadata: Map[String, Any] = Map.empty
) {
  /** Return a new token merged with additional metadata (originals preserved). */
  def withMetadata(newMeta: (String, Any)*): Token =
    copy(metadata = metadata ++ newMeta.toMap)
}

/**
 * Mutable batch of tokens, in deliberate contrast with the immutable `Token`.
 * Mutability is made explicit with `scala.collection.mutable`.
 */
final class MutableTokenBatch {
  private val buffer: mutable.ListBuffer[Token] = mutable.ListBuffer.empty
  private var processed: Boolean = false

  def tokens: List[Token] = buffer.toList

  def add(token: Token): Unit = {
    if (processed) throw new IllegalStateException("Batch already processed")
    buffer += token
  }

  def markProcessed(): Unit = { processed = true }

  def isProcessed: Boolean = processed
}

// ============================================================================
// Generic containers (variance)
// ============================================================================

/**
 * Covariant container: it only produces values of type `A`.
 */
final class TokenContainer[+A](items: Seq[A]) {
  private val stored: Vector[A] = items.toVector

  def getAll: Vector[A] = stored

  def size: Int = stored.size

  def mapTokens[B](func: A => B): Vector[B] = stored.map(func)
}

/**
 * Contravariant sink: it accepts values of any supertype of `A`.
 */
final class TokenSink[-A] {
  private val received: mutable.ListBuffer[Any] = mutable.ListBuffer.empty

  def receive(item: A): Unit = { received += item }

  def drain(): List[Any] = {
    val out = received.toList
    received.clear()
    out
  }
}

/**
 * Invariant handler: the exact type `A` must match.
 */
final class BivariantHandler[A](default: A) {
  private var value: A = default

  def get: A = value

  def set(v: A): Unit = { value = v }

  def transform(func: A => A): A = {
    value = func(value)
    value
  }
}

// ============================================================================
// Tokenizer implementations
// ============================================================================

/**
 * Abstract base tokenizer over a generic input type.
 */
abstract class BaseTokenizer[A] {

  /** Convert a single value to a token. */
  def tokenize(value: A): Token

  /** Lazy tokenization of a stream of values. */
  def tokenizeBatch(values: Iterable[A]): Iterator[Token] =
    values.iterator.map(tokenize)
}

/**
 * Sum type for the Python `Union[str, bytes]`.
 */
sealed trait StrOrBytes {
  def asString(encoding: String): String
}

object StrOrBytes {
  final case class Str(value: String) extends StrOrBytes {
    def asString(encoding: String): String = value
  }
  final case class Bytes(value: Array[Byte]) extends StrOrBytes {
    def asString(encoding: String): String = new String(value, encoding)
  }

  implicit final class StrOps(val s: String) extends AnyVal {
    def toStrOrBytes: StrOrBytes = Str(s)
  }
  implicit final class BytesOps(val b: Array[Byte]) extends AnyVal {
    def toStrOrBytes: StrOrBytes = Bytes(b)
  }
}

/**
 * Tokenizer for strings and byte arrays.
 */
class StringTokenizer(
  encoding: String = "UTF-8",
  normalizer: String => String = identity
) extends BaseTokenizer[StrOrBytes] {

  override def tokenize(value: StrOrBytes): Token = {
    val strValue = value.asString(encoding)
    val normalized = normalizer(strValue)
    Token(normalized, TokenType.STRING)
  }

  def tokenizeString(value: String): Token = tokenize(StrOrBytes.Str(value))
}

/**
 * Sum type for the numeric union the Python code accepts.
 */
sealed trait NumericValue {
  def typeName: String
}

object NumericValue {
  final case class IntValue(value: Int) extends NumericValue { val typeName = "Int" }
  final case class LongValue(value: Long) extends NumericValue { val typeName = "Long" }
  final case class FloatValue(value: Float) extends NumericValue { val typeName = "Float" }
  final case class DoubleValue(value: Double) extends NumericValue { val typeName = "Double" }
  final case class BigDecimalValue(value: BigDecimal) extends NumericValue { val typeName = "BigDecimal" }

  implicit final class IntOps(val i: Int) extends AnyVal { def toNumericValue: NumericValue = IntValue(i) }
  implicit final class LongOps(val l: Long) extends AnyVal { def toNumericValue: NumericValue = LongValue(l) }
  implicit final class DoubleOps(val d: Double) extends AnyVal { def toNumericValue: NumericValue = DoubleValue(d) }
  implicit final class BigDecimalOps(val bd: BigDecimal) extends AnyVal { def toNumericValue: NumericValue = BigDecimalValue(bd) }
}

/**
 * Tokenizer for numeric types with precision handling.
 * Scala forbids mutable default arguments, so an immutable `Map` is the default.
 */
class NumericTokenizer(
  precision: Int = 6,
  formatOptions: Map[String, Any] = Map.empty
) extends BaseTokenizer[NumericValue] {

  private val formatString = s"%.${precision}f"

  override def tokenize(value: NumericValue): Token = {
    val strValue = value match {
      case NumericValue.BigDecimalValue(bd) =>
        bd.setScale(precision, BigDecimal.RoundingMode.HALF_UP).toString()
      case NumericValue.DoubleValue(d) => formatString.format(d)
      case NumericValue.FloatValue(f) => formatString.format(f)
      case NumericValue.IntValue(i) => i.toString
      case NumericValue.LongValue(l) => l.toString
    }
    Token(strValue, TokenType.NUMERIC, Map("original_type" -> value.typeName))
  }

  def tokenizeInt(value: Int): Token = tokenize(NumericValue.IntValue(value))
  def tokenizeDouble(value: Double): Token = tokenize(NumericValue.DoubleValue(value))
  def tokenizeBigDecimal(value: BigDecimal): Token = tokenize(NumericValue.BigDecimalValue(value))
}

/**
 * Sum type for the Python `Union[datetime, date]`.
 */
sealed trait TemporalValue

object TemporalValue {
  final case class DateTime(value: LocalDateTime) extends TemporalValue
  final case class Date(value: LocalDate) extends TemporalValue

  implicit final class DateTimeOps(val dt: LocalDateTime) extends AnyVal { def toTemporalValue: TemporalValue = DateTime(dt) }
  implicit final class DateOps(val d: LocalDate) extends AnyVal { def toTemporalValue: TemporalValue = Date(d) }
}

/**
 * Tokenizer for date and date-time values.
 */
class TemporalTokenizer(
  formatStr: Option[String] = None
) extends BaseTokenizer[TemporalValue] {

  private val isoFormatter: DateTimeFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss")
  private val dateFormatter: DateTimeFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd")

  override def tokenize(value: TemporalValue): Token = {
    val formatter = formatStr
      .map(DateTimeFormatter.ofPattern)
      .getOrElse(value match {
        case TemporalValue.DateTime(_) => isoFormatter
        case TemporalValue.Date(_) => dateFormatter
      })
    val text = value match {
      case TemporalValue.DateTime(dt) => dt.format(formatter)
      case TemporalValue.Date(d) => d.format(formatter)
    }
    Token(text, TokenType.TEMPORAL)
  }
}

/**
 * Tokenizer that dispatches over several input types.
 * Scala expresses Python's overloaded `Any` dispatch as a set of typed methods
 * plus a type-class-based entry point.
 */
class UniversalTokenizer {
  private val stringTokenizer = new StringTokenizer()
  private val numericTokenizer = new NumericTokenizer()
  private val temporalTokenizer = new TemporalTokenizer()

  def tokenize(value: String): Token = stringTokenizer.tokenizeString(value)
  def tokenize(value: Array[Byte]): Token = stringTokenizer.tokenize(StrOrBytes.Bytes(value))
  def tokenize(value: Int): Token = numericTokenizer.tokenizeInt(value)
  def tokenize(value: Double): Token = numericTokenizer.tokenizeDouble(value)
  def tokenize(value: LocalDateTime): Token = temporalTokenizer.tokenize(TemporalValue.DateTime(value))
  def tokenize(value: LocalDate): Token = temporalTokenizer.tokenize(TemporalValue.Date(value))
  def tokenize[A](value: A)(implicit ev: Tokenizable[A]): Token =
    Token(ev.toToken(value), TokenType.STRUCTURED)

  def tokenizeNull: Token = Token("NULL", TokenType.NULL)
}

// ============================================================================
// Registry with nested generics
// ============================================================================

/**
 * Registry mapping keys to covariant containers, with a list of handlers.
 */
class TokenRegistry[T] {
  private val registry = mutable.Map.empty[String, TokenContainer[T]]
  private val handlers = mutable.ListBuffer.empty[T => Option[Token]]

  def register(key: String, container: TokenContainer[T]): Unit = {
    registry(key) = container
  }

  def addHandler(handler: T => Option[Token]): Unit = {
    handlers += handler
  }

  /** Process every item in a container through the handlers (first match wins). */
  def process(key: String): List[Option[Token]] = {
    registry.get(key).map { container =>
      container.getAll.map { item =>
        handlers.view.map(_(item)).collectFirst { case Some(t) => t }.map(identity)
      }.toList
    }.getOrElse(Nil)
  }
}

// ============================================================================
// Functor / monad over a wrapped value
// ============================================================================

/**
 * A minimal functor wrapping a single value.
 */
class TokenFunctor[+A](private val value: A) {
  def map[B](func: A => B): TokenFunctor[B] = new TokenFunctor(func(value))

  def flatMap[B](func: A => TokenFunctor[B]): TokenFunctor[B] = func(value)

  def getOrElse[B >: A](default: B): B =
    if (value == null) default else value

  def get: A = value
}

object TokenFunctor {
  def apply[A](value: A): TokenFunctor[A] = new TokenFunctor(value)
}

/**
 * Extended monad operations on top of the functor.
 */
class TokenMonad[+A](private val value: A) extends TokenFunctor[A](value) {
  def ap[B](funcWrapped: TokenMonad[A => B]): TokenMonad[B] =
    new TokenMonad(funcWrapped.get(value))
}

object TokenMonad {
  def pure[A](value: A): TokenMonad[A] = new TokenMonad(value)
}

// ============================================================================
// JSON structure tokenization (circe)
// ============================================================================

/**
 * Tokenizer for JSON structures, using circe's `Json` ADT.
 */
class JsonTokenizer(pretty: Boolean = false) {

  private def render(json: Json): String =
    if (pretty) json.spaces2 else json.noSpaces

  def tokenize(json: Json): Token =
    Token(render(json), TokenType.STRUCTURED, Map("json" -> true))

  /** Parse a JSON string and tokenize it, surfacing parse failures as `Left`. */
  def tokenizeString(text: String): Either[String, Token] =
    io.circe.parser.parse(text).left.map(_.getMessage).map(tokenize)

  /** Extract and tokenize the value at a dotted path; `None` if the path is absent. */
  def tokenizePath(json: Json, path: String): Option[Token] = {
    val parts = path.split(".").toList
    def descend(current: Json, rest: List[String]): Option[Json] = rest match {
      case Nil => Some(current)
      case head :: tail =>
        current.asObject.flatMap(_.apply(head))
          .orElse {
            current.asArray.flatMap { arr =>
              head.toIntOption.flatMap { idx =>
                if (idx >= 0 && idx < arr.size) Some(arr(idx)) else None
              }
            }
          }
          .flatMap(descend(_, tail))
    }
    descend(json, parts).map(tokenize)
  }
}

// ============================================================================
// Whitespace tokenizer
// ============================================================================

/**
 * Basic whitespace tokenizer with optional lowercasing, length bounds and
 * punctuation stripping.
 */
class WhitespaceTokenizer(
  lowercase: Boolean = false,
  minLength: Int = 0,
  maxLength: Option[Int] = None,
  stripPunctuation: Boolean = false
) {
  private val punctuation: Set[Char] = ".,!?;:'\\"()[]{}".toSet

  private def stripPunct(s: String): String = {
    val chars = s.toArray
    var start = 0
    while (start < chars.length && punctuation.contains(chars(start))) start += 1
    var end = chars.length
    while (end > start && punctuation.contains(chars(end - 1))) end -= 1
    new String(chars, start, end - start)
  }

  private def processToken(word: String): Option[String] = {
    var result = word
    if (stripPunctuation) result = stripPunct(result)
    if (lowercase) result = result.toLowerCase
    if (result.length < minLength) return None
    maxLength.foreach { max => if (result.length > max) result = result.take(max) }
    if (result.isEmpty) None else Some(result)
  }

  def tokenize(text: String): List[Token] = {
    val words = text.split("\\\\s+").filter(_.nonEmpty)
    words.zipWithIndex.flatMap { case (word, i) =>
      processToken(word).map { processed =>
        Token(processed, TokenType.STRING, Map("position" -> i, "original" -> word))
      }
    }.toList
  }

  def tokenizeToStrings(text: String): List[String] =
    tokenize(text).map(_.value)

  def tokenizeWithPositions(text: String): List[(String, Int, Int)] = {
    val words = text.split("\\\\s+").filter(_.nonEmpty)
    var currentPos = 0
    words.flatMap { word =>
      val start = text.indexOf(word, currentPos)
      val end = start + word.length
      currentPos = end
      processToken(word).map { processed => (processed, start, end) }
    }.toList
  }

  def countTokens(text: String): Int = tokenize(text).size
}

// ============================================================================
// Builder pattern with fluent interface
// ============================================================================

/**
 * Fluent builder for tokenizers. Each `with*` method returns the builder so
 * calls can be chained; `build` assembles the final function.
 */
class TokenizerBuilder[T] {
  private val normalizers = mutable.ListBuffer.empty[String => String]
  private val validators = mutable.ListBuffer.empty[T => Boolean]
  private val metadata = mutable.Map.empty[String, Any]

  def withNormalizer(normalizer: String => String): TokenizerBuilder[T] = {
    normalizers += normalizer
    this
  }

  def withValidator(validator: T => Boolean): TokenizerBuilder[T] = {
    validators += validator
    this
  }

  def withMetadata(entries: (String, Any)*): TokenizerBuilder[T] = {
    metadata ++= entries
    this
  }

  def build(): T => Token = { value =>
    validators.find(v => !v(value)) match {
      case Some(_) => throw new IllegalArgumentException(s"Validation failed for $value")
      case None =>
        val strValue = value.toString
        val normalized = normalizers.foldLeft(strValue)((acc, n) => n(acc))
        Token(normalized, TokenType.STRING, metadata.toMap)
    }
  }
}

object TokenizerBuilder {
  def apply[T](): TokenizerBuilder[T] = new TokenizerBuilder[T]()
}
'''


def generate_scala(output_path: str) -> str:
    """Write the idiomatic Scala translation to *output_path* and return it."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write(SCALA_SOURCE)
    return output_path


# Required elements that must appear in the emitted source (task contract).
REQUIRED_ELEMENTS = [
    "TokenType", "Token", "BaseTokenizer", "StringTokenizer",
    "NumericTokenizer", "TemporalTokenizer", "UniversalTokenizer",
    "WhitespaceTokenizer", "TokenizerBuilder",
    "def tokenize", "def tokenizeBatch", "def toToken", "def withMetadata",
]


def validate_source(source: str) -> list:
    """Return a list of human-readable problems (empty when the source is OK)."""
    problems = []
    for element in REQUIRED_ELEMENTS:
        if element not in source:
            problems.append(f"missing required element: {element}")
    if "package tokenizer" not in source:
        problems.append("missing 'package tokenizer' declaration")
    return problems
