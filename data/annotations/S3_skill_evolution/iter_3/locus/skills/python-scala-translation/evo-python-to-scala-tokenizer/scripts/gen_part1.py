# Part 1 of the Scala source (header through TemporalTokenizer).
PART1 = r'''package tokenizer

/**
 * Tokenizer module for converting various input types to standardized string tokens.
 *
 * Idiomatic Scala translation of the Python tokenizer, emphasizing:
 * - Immutability by default (val, case classes, immutable collections)
 * - Algebraic data types (sealed traits) for Python union/enum types
 * - Type classes for Python Protocol / structural typing
 * - Option / Either / Try for absence, failure and error handling
 * - Pattern matching for runtime type dispatch
 */

import java.time.{LocalDate, LocalDateTime}
import java.time.format.DateTimeFormatter
import scala.collection.mutable
import scala.util.{Try, Success, Failure}
import scala.language.implicitConversions
import io.circe.{Json, ParsingFailure}
import io.circe.parser.parse

// ============================================================================
// Type classes (Scala's structural typing, replacing Python Protocols)
// ============================================================================

/**
 * Type class for any value that can be rendered to a token string.
 * Scala's equivalent of Python's `Tokenizable` Protocol.
 */
trait Tokenizable[A] {
  def toToken(a: A): String
}

object Tokenizable {
  def apply[A](implicit ev: Tokenizable[A]): Tokenizable[A] = ev

  implicit class TokenizableOps[A](val a: A) extends AnyVal {
    def toToken(implicit ev: Tokenizable[A]): String = ev.toToken(a)
  }

  implicit val stringTokenizable: Tokenizable[String] = (a: String) => a
  implicit val intTokenizable: Tokenizable[Int] = (a: Int) => a.toString
  implicit val longTokenizable: Tokenizable[Long] = (a: Long) => a.toString
  implicit val doubleTokenizable: Tokenizable[Double] = (a: Double) => a.toString
  implicit val boolTokenizable: Tokenizable[Boolean] = (a: Boolean) => a.toString
}

/** Type class for values that expose a length. */
trait HasLength[A] {
  def length(a: A): Int
}

object HasLength {
  implicit val stringHasLength: HasLength[String] = (a: String) => a.length
  implicit def seqHasLength[T]: HasLength[Seq[T]] = (a: Seq[T]) => a.length
}

/** Contravariant processor that consumes tokens. */
trait TokenProcessor[-A] {
  def process(item: A): Unit
}

// ============================================================================
// Enumerations
// ============================================================================

/** Token type enumeration (Scala 2.13 sealed-trait style). */
sealed trait TokenType {
  def value: String
  override def toString: String = value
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
// Core Token types
// ============================================================================

/**
 * Immutable token representation. A Scala case class is immutable by default,
 * so `copy` replaces the manual reconstruction used in Python.
 */
final case class Token(
  value: String,
  tokenType: TokenType,
  metadata: Map[String, Any] = Map.empty
) {
  /** Return a new token with the given metadata entries merged in. */
  def withMetadata(newMeta: (String, Any)*): Token =
    copy(metadata = metadata ++ newMeta.toMap)
}

/**
 * Mutable batch of tokens (the explicit-mutable contrast to immutable Token).
 * Mutability is deliberate here and made explicit via `mutable` collections.
 */
final class MutableTokenBatch {
  private val buffer: mutable.ListBuffer[Token] = mutable.ListBuffer.empty
  private var processed: Boolean = false

  def tokens: List[Token] = buffer.toList

  /** Append a token; fail fast if the batch has already been processed. */
  def add(token: Token): Unit = {
    if (processed) throw new IllegalStateException("Batch already processed")
    buffer += token
  }

  def markProcessed(): Unit = { processed = true }
  def isProcessed: Boolean = processed
}

// ============================================================================
// Generic containers (variance mirrors the Python TypeVars)
// ============================================================================

/** Covariant container - can return subtypes. */
class TokenContainer[+A](items: Seq[A]) {
  private val stored: Vector[A] = items.toVector
  def getAll: Vector[A] = stored
  def mapTokens[B](func: A => B): Vector[B] = stored.map(func)
  def size: Int = stored.size
}

/** Contravariant sink - can accept supertypes. */
class TokenSink[-A] {
  private val received: mutable.ListBuffer[Any] = mutable.ListBuffer.empty
  def receive(item: A): Unit = { received += item }
  def drain(): List[Any] = {
    val out = received.toList
    received.clear()
    out
  }
}

/** Invariant handler - exact type matching required. */
class BivariantHandler[A](private var value: A) {
  def get: A = value
  def set(newVal: A): Unit = { value = newVal }
  def transform(func: A => A): A = { value = func(value); value }
}

// ============================================================================
// Tokenizer implementations
// ============================================================================

/** Abstract base tokenizer with a generic input type. */
abstract class BaseTokenizer[A] {
  /** Convert a single value to a token. */
  def tokenize(value: A): Token

  /** Lazy tokenization of many values using an Iterator. */
  def tokenizeBatch(values: Iterable[A]): Iterator[Token] =
    values.iterator.map(tokenize)
}

/** Union type for String or Array[Byte] (Python's `str | bytes`). */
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

  implicit def fromString(s: String): StrOrBytes = Str(s)
  implicit def fromBytes(b: Array[Byte]): StrOrBytes = Bytes(b)
}

/** Tokenizer for string and bytes types. */
class StringTokenizer(
  encoding: String = "UTF-8",
  normalizer: String => String = identity
) extends BaseTokenizer[StrOrBytes] {

  override def tokenize(value: StrOrBytes): Token = {
    val strValue = value.asString(encoding)
    Token(normalizer(strValue), TokenType.STRING)
  }

  /** Convenience for tokenizing a plain String. */
  def tokenizeString(value: String): Token = tokenize(StrOrBytes.Str(value))
}

/** Numeric value ADT (Scala has no single numeric supertype). */
sealed trait NumericValue {
  def typeName: String
}

object NumericValue {
  final case class IntValue(value: Int) extends NumericValue { val typeName = "Int" }
  final case class LongValue(value: Long) extends NumericValue { val typeName = "Long" }
  final case class FloatValue(value: Float) extends NumericValue { val typeName = "Float" }
  final case class DoubleValue(value: Double) extends NumericValue { val typeName = "Double" }
  final case class BigDecimalValue(value: BigDecimal) extends NumericValue { val typeName = "BigDecimal" }

  implicit def fromInt(i: Int): NumericValue = IntValue(i)
  implicit def fromLong(l: Long): NumericValue = LongValue(l)
  implicit def fromFloat(f: Float): NumericValue = FloatValue(f)
  implicit def fromDouble(d: Double): NumericValue = DoubleValue(d)
  implicit def fromBigDecimal(bd: BigDecimal): NumericValue = BigDecimalValue(bd)
}

/** Tokenizer for numeric types with precision handling. */
class NumericTokenizer(
  precision: Int = 6,
  formatOptions: Map[String, Any] = Map.empty
) extends BaseTokenizer[NumericValue] {

  private val formatString: String = f"%%.${precision}f"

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
  def tokenizeLong(value: Long): Token = tokenize(NumericValue.LongValue(value))
  def tokenizeDouble(value: Double): Token = tokenize(NumericValue.DoubleValue(value))
  def tokenizeBigDecimal(value: BigDecimal): Token = tokenize(NumericValue.BigDecimalValue(value))
}

/** Temporal value ADT (datetime vs date). */
sealed trait TemporalValue

object TemporalValue {
  final case class DateTime(value: LocalDateTime) extends TemporalValue
  final case class Date(value: LocalDate) extends TemporalValue

  implicit def fromLocalDateTime(dt: LocalDateTime): TemporalValue = DateTime(dt)
  implicit def fromLocalDate(d: LocalDate): TemporalValue = Date(d)
}

/** Tokenizer for date/time types. */
class TemporalTokenizer(
  formatStr: Option[String] = None
) extends BaseTokenizer[TemporalValue] {

  private val isoFormat: DateTimeFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss")
  private val dateFormat: DateTimeFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd")

  override def tokenize(value: TemporalValue): Token = {
    val formatter = formatStr match {
      case Some(fmt) => DateTimeFormatter.ofPattern(fmt)
      case None => value match {
        case _: TemporalValue.DateTime => isoFormat
        case _: TemporalValue.Date => dateFormat
      }
    }
    val strValue = value match {
      case TemporalValue.DateTime(dt) => dt.format(formatter)
      case TemporalValue.Date(d) => d.format(formatter)
    }
    Token(strValue, TokenType.TEMPORAL)
  }

  def tokenizeDateTime(value: LocalDateTime): Token = tokenize(TemporalValue.DateTime(value))
  def tokenizeDate(value: LocalDate): Token = tokenize(TemporalValue.Date(value))
}
'''
