-- | A complete RFC 8259 JSON parser written with the combinator library.
--
-- The grammar reads almost like the spec's railroad diagrams:
--
-- > value  = object | array | string | number | true | false | null
-- > object = '{' (string ':' value) `sepBy` ',' '}'
-- > array  = '[' value `sepBy` ',' ']'
--
-- Strictness matches the RFC: no trailing commas, no leading zeros, no
-- single quotes or comments, no raw control characters in strings, and
-- @\\u@ escapes must form valid UTF-16 surrogate pairs.
module Json.Parser
  ( parseJSON
  , jsonDocument
  , jsonValue
  , jsonString
  , jsonNumber
  ) where

import Control.Applicative (many, some, (<|>))
import Data.Char (chr, digitToInt, isDigit)

import Json
import Parser.Char
import Parser.Combinators
import Parser.Core

-- | Parse a whole JSON document.
parseJSON :: String -> Either ParseError JSON
parseJSON = runParser jsonDocument

-- | Leading whitespace, one value, trailing whitespace, end of input.
jsonDocument :: Parser JSON
jsonDocument = ws *> jsonValue <* eof

-- | JSON's four whitespace characters (and only those). Unlabelled so it
-- never clutters error messages.
ws :: Parser ()
ws = skipMany (satisfy (`elem` " \t\r\n"))

-- | A token followed by optional whitespace.
tok :: Parser a -> Parser a
tok p = p <* ws

sym :: Char -> Parser Char
sym = tok . char

-- | Any JSON value, with trailing whitespace. Each alternative starts with
-- a distinct character, so the choice is fully predictive: no 'try' needed.
jsonValue :: Parser JSON
jsonValue =
  tok
    ( choice
        [ JObject <$> object
        , JArray <$> array
        , JString <$> jsonString
        , JNumber <$> jsonNumber
        , JBool True <$ string "true"
        , JBool False <$ string "false"
        , JNull <$ string "null"
        ]
        <?> "JSON value"
    )

object :: Parser [(String, JSON)]
object = between (sym '{') (char '}') (member `sepBy` sym ',')
  where
    member = do
      k <- tok jsonString <?> "object key (a string)"
      _ <- sym ':'
      v <- jsonValue
      pure (k, v)

array :: Parser [JSON]
array = between (sym '[') (char ']') (jsonValue `sepBy` sym ',')

-- | A string literal, with escapes decoded.
jsonString :: Parser String
jsonString = (char '"' *> many strChar <* (char '"' <?> "closing '\"'")) <?> "string"
  where
    strChar = (char '\\' *> escape) <|> (satisfy plain <?> "string character")
    plain c = c /= '"' && c /= '\\' && c >= ' '

escape :: Parser Char
escape =
  choice
    [ '"' <$ char '"'
    , '\\' <$ char '\\'
    , '/' <$ char '/'
    , '\b' <$ char 'b'
    , '\f' <$ char 'f'
    , '\n' <$ char 'n'
    , '\r' <$ char 'r'
    , '\t' <$ char 't'
    , char 'u' *> unicodeEscape
    ]
    <?> "escape sequence"

-- | The four hex digits after @\\u@. Characters outside the Basic
-- Multilingual Plane arrive as a UTF-16 surrogate pair, @\\uD83D\\uDE00@,
-- which we recombine into one code point.
unicodeEscape :: Parser Char
unicodeEscape = do
  hi <- hex4
  if isHigh hi
    then do
      _  <- string "\\u" <?> "low surrogate (\\uDC00-\\uDFFF)"
      lo <- hex4
      if isLow lo
        then pure (chr (0x10000 + (hi - 0xD800) * 0x400 + (lo - 0xDC00)))
        else fail "invalid low surrogate in \\u escape"
    else
      if isLow hi
        then fail "unpaired low surrogate in \\u escape"
        else pure (chr hi)
  where
    hex4   = foldl (\acc d -> acc * 16 + digitToInt d) 0 <$> count 4 hexDigit
    isHigh n = n >= 0xD800 && n <= 0xDBFF
    isLow n  = n >= 0xDC00 && n <= 0xDFFF

-- | @-? (0 | [1-9][0-9]*) (. [0-9]+)? ([eE] [+-]? [0-9]+)?@
jsonNumber :: Parser Double
jsonNumber = number <?> "number"
  where
    number = do
      sign <- option "" (string "-")
      whole <- string "0" <|> ((:) <$> satisfy nonZero <*> many digit) <?> "digit"
      frac <- option "" (char '.' *> some digit)
      ex <- option 0 exponentPart
      pure (toDouble sign whole frac ex)
    nonZero c = isDigit c && c /= '0'
    exponentPart = do
      _ <- oneOf "eE" <?> "exponent"
      neg <- option False ((True <$ char '-') <|> (False <$ char '+'))
      ds <- some digit
      let e = read ds :: Integer
      pure (if neg then negate e else e)

-- | Build the Double from the textual parts. The exponent is clamped first:
-- once it is past the input's own length plus 400 the result is already
-- +-Infinity or 0, and clamping keeps @1e999999999@ from building an
-- enormous Integer inside 'read'.
toDouble :: String -> String -> String -> Integer -> Double
toDouble sign whole frac ex = read (sign ++ whole ++ "." ++ frac' ++ "e" ++ show ex')
  where
    frac' = if null frac then "0" else frac
    limit = fromIntegral (400 + length whole + length frac)
    ex'   = max (negate limit) (min limit ex)
