-- | Token-level helpers for grammars that allow whitespace between tokens.
--
-- Convention: every token parser consumes the whitespace /after/ itself
-- ('lexeme'), and the top-level parser skips leading whitespace once. That
-- way no grammar rule ever has to think about spaces.
module Parser.Lexer
  ( lexeme
  , symbol
  , parens
  , brackets
  , braces
  , commaSep
  , natural
  , float
  , identifier
  ) where

import Control.Applicative (many, some, (<|>))
import Data.Char (isAlpha, isAlphaNum)

import Parser.Char
import Parser.Combinators
import Parser.Core

-- | Run @p@, then skip trailing whitespace.
lexeme :: Parser a -> Parser a
lexeme p = p <* spaces

-- | An exact string as a token.
symbol :: String -> Parser String
symbol = lexeme . string

parens, brackets, braces :: Parser a -> Parser a
parens   = between (symbol "(") (symbol ")")
brackets = between (symbol "[") (symbol "]")
braces   = between (symbol "{") (symbol "}")

-- | Zero or more @p@ separated by commas.
commaSep :: Parser a -> Parser [a]
commaSep p = p `sepBy` symbol ","

-- | A non-negative decimal integer.
natural :: Parser Integer
natural = lexeme (read <$> some digit) <?> "natural number"

-- | A decimal number with optional fraction and exponent: @42@, @3.14@,
-- @6.02e23@.
float :: Parser Double
float = lexeme num <?> "number"
  where
    num = do
      whole <- some digit
      frac  <- option "" (char '.' *> some digit)
      ex    <- option "" $ do
        _  <- oneOf "eE" <?> "exponent"
        sg <- option "" (string "-" <|> ("" <$ string "+"))
        ds <- some digit
        pure (sg ++ ds)
      pure (read (whole ++ "." ++ orZero frac ++ "e" ++ orZero ex))
    orZero s = if null s then "0" else s

-- | A letter or underscore followed by letters, digits or underscores.
identifier :: Parser String
identifier = lexeme ((:) <$> satisfy start <*> many (satisfy rest)) <?> "identifier"
  where
    start c = isAlpha c || c == '_'
    rest c  = isAlphaNum c || c == '_'
