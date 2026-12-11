# Part 2 of the Scala source (UniversalTokenizer through TokenizerBuilder).
PART2 = r'''
// ============================================================================
// Universal tokenizer: pattern matching replaces Python's overloaded dispatch
// ============================================================================

/**
 * Universal tokenizable value - Scala's ADT approach to Python's Union type.
 */
sealed trait TokenizableValue

object TokenizableValue {
  final case class StringVal(value: String) extends TokenizableValue
  final case class BytesVal(value: Array[Byte]) extends TokenizableValue
  final case class IntVal(value: Int) extends TokenizableValue
  final case class LongVal(value: Long) extends TokenizableValue
  final case class DoubleVal(value: Double) extends TokenizableValue
  final case class BigDecimalVal(value: BigDecimal) extends TokenizableValue
  final case class DateTimeVal(value: LocalDateTime) extends TokenizableValue
  final case class DateVal(value: LocalDate) extends TokenizableValue
  final case class CustomVal[A](value: A)(implicit ev: Tokenizable[A]) extends TokenizableValue {
    def toToken: String = ev.toToken(value)
  }
  case object NullVal extends TokenizableValue

  implicit def fromString(s: String): TokenizableValue = StringVal(s)
  implicit def fromInt(i: Int): TokenizableValue = IntVal(i)
  implicit def fromDouble(d: Double): TokenizableValue = DoubleVal(d)
  implicit def fromDateTime(dt: LocalDateTime): TokenizableValue = DateTimeVal(dt)
}

/**
 * Tokenizer that dispatches on the runtime value type.
 * Scala's pattern matching provides compile-time exhaustiveness checking,
 * unlike Python's runtime isinstance checks.
 */
class UniversalTokenizer {
  private val stringTokenizer = new StringTokenizer()
  private val numericTokenizer = new NumericTokenizer()
  private val temporalTokenizer = new TemporalTokenizer()

  /** Dispatch to the appropriate tokenizer based on the value type. */
  def tokenize(value: TokenizableValue): Token = value match {
    case TokenizableValue.NullVal => Token("NULL", TokenType.NULL)
    case TokenizableValue.StringVal(s) => stringTokenizer.tokenizeString(s)
    case TokenizableValue.BytesVal(b) => stringTokenizer.tokenize(StrOrBytes.Bytes(b))
    case TokenizableValue.IntVal(i) => numericTokenizer.tokenizeInt(i)
    case TokenizableValue.LongVal(l) => numericTokenizer.tokenizeLong(l)
    case TokenizableValue.DoubleVal(d) => numericTokenizer.tokenizeDouble(d)
    case TokenizableValue.BigDecimalVal(bd) => numericTokenizer.tokenizeBigDecimal(bd)
    case TokenizableValue.DateTimeVal(dt) => temporalTokenizer.tokenizeDateTime(dt)
    case TokenizableValue.DateVal(d) => temporalTokenizer.tokenizeDate(d)
    case c: TokenizableValue.CustomVal[_] => Token(c.toToken, TokenType.STRUCTURED)
  }

  // Convenience overloads for common concrete types.
  def tokenize(value: String): Token = tokenize(TokenizableValue.StringVal(value))
  def tokenize(value: Int): Token = tokenize(TokenizableValue.IntVal(value))
  def tokenize(value: Double): Token = tokenize(TokenizableValue.DoubleVal(value))
  def tokenize(value: LocalDateTime): Token = tokenize(TokenizableValue.DateTimeVal(value))
  def tokenize(value: LocalDate): Token = tokenize(TokenizableValue.DateVal(value))
  def tokenizeNull: Token = tokenize(TokenizableValue.NullVal)
}

// ============================================================================
// Nested generics with mixed mutability
// ============================================================================

/**
 * Registry with complex nested generic types.
 * Mutable collections are used explicitly where accumulation is required.
 */
class TokenRegistry[A] {
  private val registry: mutable.Map[String, TokenContainer[A]] = mutable.Map.empty
  private val handlers: mutable.ListBuffer[A => Option[Token]] = mutable.ListBuffer.empty

  def register(key: String, container: TokenContainer[A]): Unit = { registry(key) = container }
  def addHandler(handler: A => Option[Token]): Unit = { handlers += handler }

  /** Process all items in a container through all handlers (first match wins). */
  def process(key: String): List[Option[Token]] =
    registry.get(key) match {
      case None => Nil
      case Some(container) =>
        container.getAll.map { item =>
          handlers.iterator.map(_(item)).find(_.isDefined).flatten
        }.toList
    }
}

// ============================================================================
// Functor / Monad (true higher-kinded types in Scala)
// ============================================================================

/** Functor for tokens. */
class TokenFunctor[A](protected val value: A) {
  def map[B](func: A => B): TokenFunctor[B] = new TokenFunctor(func(value))
  def flatMap[B](func: A => TokenFunctor[B]): TokenFunctor[B] = func(value)
  def getOrElse(default: => A): A = if (value != null) value else default
  def get: A = value
}

/** Monad for tokens with an applicative `ap`. */
class TokenMonad[A](value: A) extends TokenFunctor[A](value) {
  override def map[B](func: A => B): TokenMonad[B] = new TokenMonad(func(value))
  override def flatMap[B](func: A => TokenFunctor[B]): TokenMonad[B] =
    func(value) match {
      case tm: TokenMonad[B] => tm
      case tf => new TokenMonad(tf.get)
    }
  /** Applicative apply. */
  def ap[B](funcWrapped: TokenMonad[A => B]): TokenMonad[B] =
    new TokenMonad(funcWrapped.value(value))
}

object TokenMonad {
  def pure[A](value: A): TokenMonad[A] = new TokenMonad(value)
}

// ============================================================================
// JSON structure tokenization (Circe)
// ============================================================================

/**
 * Tokenizer for JSON structures using Circe.
 * Circe provides type-safe JSON handling in Scala.
 */
class JsonTokenizer(pretty: Boolean = false) {

  def tokenize(value: Json): Token = {
    val jsonStr = if (pretty) value.spaces2 else value.noSpaces
    Token(jsonStr, TokenType.STRUCTURED, Map("json" -> true))
  }

  /** Parse and tokenize a JSON string, surfacing parse failures as a Left. */
  def tokenizeString(jsonString: String): Either[ParsingFailure, Token] =
    parse(jsonString).map(tokenize)

  /** Extract and tokenize the value at a dotted JSON path. */
  def tokenizePath(value: Json, path: String): Option[Token] = {
    val parts = path.split('.').toList
    def navigate(current: Json, remaining: List[String]): Option[Json] =
      remaining match {
        case Nil => Some(current)
        case part :: rest =>
          if (part.forall(_.isDigit)) {
            current.asArray.flatMap(_.lift(part.toInt)).flatMap(navigate(_, rest))
          } else {
            current.asObject.flatMap(_.apply(part)).flatMap(navigate(_, rest))
          }
      }
    navigate(value, parts).map(tokenize)
  }
}

// ============================================================================
// Whitespace tokenizer - basic text tokenization
// ============================================================================

/**
 * Basic tokenizer that splits text by whitespace.
 * A fundamental tokenization operation used in NLP and text processing.
 */
class WhitespaceTokenizer(
  lowercase: Boolean = false,
  minLength: Int = 0,
  maxLength: Option[Int] = None,
  stripPunctuation: Boolean = false
) {

  private val punctuation: Set[Char] = Set('.', ',', '!', '?', ';', ':', '\'', '"', '(', ')', '[', ']', '{', '}')

  private def processToken(word: String): Option[String] = {
    var processed = word
    if (stripPunctuation) {
      processed = processed.dropWhile(punctuation.contains).reverse.dropWhile(punctuation.contains).reverse
    }
    if (lowercase) processed = processed.toLowerCase
    if (processed.length < minLength) return None
    maxLength.foreach { max => if (processed.length > max) processed = processed.take(max) }
    if (processed.isEmpty) None else Some(processed)
  }

  /** Split text by whitespace and return a list of tokens. */
  def tokenize(text: String): List[Token] =
    text.split("\\s+").toList.filter(_.nonEmpty).zipWithIndex.flatMap { case (word, i) =>
      processToken(word).map { processed =>
        Token(processed, TokenType.STRING, Map("position" -> i, "original" -> word))
      }
    }

  /** Convenience method returning just the token strings. */
  def tokenizeToStrings(text: String): List[String] = tokenize(text).map(_.value)

  /** Tokenize text and return (token, start, end) character positions. */
  def tokenizeWithPositions(text: String): List[(String, Int, Int)] = {
    val words = text.split("\\s+").toList.filter(_.nonEmpty)
    var currentPos = 0
    words.flatMap { word =>
      val start = text.indexOf(word, currentPos)
      val end = start + word.length
      currentPos = end
      processToken(word).map(processed => (processed, start, end))
    }
  }

  /** Number of tokens in the text. */
  def countTokens(text: String): Int = tokenize(text).size
}

// ============================================================================
// Builder pattern with a fluent, type-safe interface
// ============================================================================

/**
 * Fluent builder for creating tokenizers.
 * Scala's type system keeps the chained return type safe.
 */
class TokenizerBuilder[A] {
  private val normalizers: mutable.ListBuffer[String => String] = mutable.ListBuffer.empty
  private val validators: mutable.ListBuffer[A => Boolean] = mutable.ListBuffer.empty
  private var metadata: Map[String, Any] = Map.empty

  def withNormalizer(normalizer: String => String): TokenizerBuilder[A] = { normalizers += normalizer; this }
  def withValidator(validator: A => Boolean): TokenizerBuilder[A] = { validators += validator; this }
  def withMetadata(meta: (String, Any)*): TokenizerBuilder[A] = { metadata = metadata ++ meta.toMap; this }

  /** Build the final tokenizer function. */
  def build(): A => Token = {
    val norm = normalizers.toList
    val valid = validators.toList
    val meta = metadata
    (value: A) => {
      valid.foreach { v => if (!v(value)) throw new IllegalArgumentException(s"Validation failed for $value") }
      var strValue = value.toString
      norm.foreach { n => strValue = n(strValue) }
      Token(strValue, TokenType.STRING, meta)
    }
  }
}

object TokenizerBuilder {
  def apply[A](): TokenizerBuilder[A] = new TokenizerBuilder[A]()
}
'''
