-- | A tiny jq-style path language, parsed with the same combinators:
--
-- > .store.books[0].title      a key, an index, another key
-- > .store.books[*].author     every element of an array
-- > .store.books[-1]           negative indexes count from the end
-- > .["key with spaces"]       quoted keys
-- > .                          the whole document
module Json.Path
  ( Path
  , Segment (..)
  , parsePath
  , select
  ) where

import Control.Applicative (many, (<|>))
import Data.Char (isAlphaNum)

import Json
import Json.Parser (jsonString)
import Parser.Char
import Parser.Combinators
import Parser.Core

-- | One step into a document.
data Segment
  = Key String   -- ^ @.name@ or @["name"]@
  | Index Int    -- ^ @[3]@ or @[-1]@
  | Wildcard     -- ^ @.*@ or @[*]@: every child of an array or object
  deriving (Eq, Show)

type Path = [Segment]

-- | Parse a path expression.
parsePath :: String -> Either ParseError Path
parsePath = runParser (root <|> (many segment <* eof))
  where
    root = try ([] <$ char '.' <* eof)

segment :: Parser Segment
segment = dotted <|> bracketed <?> "'.' or '['"
  where
    dotted = char '.' *> (Wildcard <$ char '*' <|> Key <$> bareKey)
    bareKey = some1 (satisfy (\c -> isAlphaNum c || c `elem` "_-$")) <?> "key"
    bracketed = between (char '[') (char ']' <?> "']'") inner
    inner =
      choice
        [ Wildcard <$ char '*'
        , Key <$> jsonString
        , Index <$> int
        ]
    int = do
      neg <- option False (True <$ char '-')
      n <- read <$> some1 digit <?> "index"
      pure (if neg then negate n else n)
    some1 p = (:) <$> p <*> many p

-- | Every value the path reaches. A key or index that does not exist simply
-- contributes nothing, so a typo yields @[]@ rather than a crash.
select :: Path -> JSON -> [JSON]
select [] v = [v]
select (s : rest) v = concatMap (select rest) (step s v)
  where
    step (Key k) (JObject kvs) = [x | (k', x) <- kvs, k' == k]
    step (Index i) (JArray xs)
      | i >= 0, i < n      = [xs !! i]
      | i < 0, i >= negate n = [xs !! (n + i)]
      where
        n = length xs
    step Wildcard (JArray xs)   = xs
    step Wildcard (JObject kvs) = map snd kvs
    step _ _ = []
