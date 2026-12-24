-- | Character-level parsers, all built on 'satisfy' and labelled so that
-- error messages name what was wanted.
module Parser.Char
  ( anyChar
  , char
  , oneOf
  , noneOf
  , digit
  , hexDigit
  , letter
  , upper
  , lower
  , alphaNum
  , space
  , spaces
  , newline
  ) where

import Control.Applicative (many)
import Data.Char (isAlpha, isAlphaNum, isDigit, isHexDigit, isLower, isSpace, isUpper)

import Parser.Core

-- | Any single character.
anyChar :: Parser Char
anyChar = satisfy (const True) <?> "any character"

-- | Exactly the given character.
char :: Char -> Parser Char
char c = satisfy (== c) <?> show c

-- | Any of the given characters.
oneOf :: [Char] -> Parser Char
oneOf cs = satisfy (`elem` cs) <?> ("one of " ++ show cs)

-- | Any character except the given ones.
noneOf :: [Char] -> Parser Char
noneOf cs = satisfy (`notElem` cs) <?> ("none of " ++ show cs)

digit, hexDigit, letter, upper, lower, alphaNum, space, newline :: Parser Char
digit    = satisfy isDigit    <?> "digit"
hexDigit = satisfy isHexDigit <?> "hexadecimal digit"
letter   = satisfy isAlpha    <?> "letter"
upper    = satisfy isUpper    <?> "uppercase letter"
lower    = satisfy isLower    <?> "lowercase letter"
alphaNum = satisfy isAlphaNum <?> "letter or digit"
space    = satisfy isSpace    <?> "space"
newline  = char '\n'

-- | Skip any amount of whitespace. Deliberately unlabelled: optional
-- whitespace should not show up in every "expecting ..." list.
spaces :: Parser ()
spaces = () <$ many (satisfy isSpace)
