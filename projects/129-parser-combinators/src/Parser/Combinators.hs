-- | Generic combinators. None of these need access to the parser's
-- internals: they are ordinary functions over any 'Alternative' / 'Monad',
-- which is the whole point of the combinator style.
module Parser.Combinators
  ( option
  , optional
  , choice
  , between
  , count
  , skipMany
  , skipSome
  , sepBy
  , sepBy1
  , sepEndBy
  , endBy
  , manyTill
  , chainl1
  , chainr1
  , chainl
  ) where

import Control.Applicative (Alternative (..), optional)
import Control.Monad (replicateM)

-- | @option x p@ runs @p@, or returns @x@ if @p@ fails without consuming.
option :: Alternative f => a -> f a -> f a
option x p = p <|> pure x

-- | The first alternative that succeeds (or consumes).
choice :: Alternative f => [f a] -> f a
choice = foldr (<|>) empty

-- | @between open close p@ parses @open@, then @p@, then @close@.
between :: Applicative f => f open -> f close -> f a -> f a
between open close p = open *> p <* close

-- | Exactly @n@ occurrences.
count :: Applicative f => Int -> f a -> f [a]
count = replicateM

skipMany, skipSome :: Alternative f => f a -> f ()
skipMany p = () <$ many p
skipSome p = () <$ some p

-- | Zero or more @p@ separated by @sep@.
sepBy :: Alternative f => f a -> f sep -> f [a]
sepBy p sep = sepBy1 p sep <|> pure []

-- | One or more @p@ separated by @sep@.
sepBy1 :: Alternative f => f a -> f sep -> f [a]
sepBy1 p sep = (:) <$> p <*> many (sep *> p)

-- | Zero or more @p@ separated by @sep@, with an optional trailing @sep@.
sepEndBy :: (Alternative f, Monad f) => f a -> f sep -> f [a]
sepEndBy p sep = go <|> pure []
  where
    go = do
      x <- p
      (sep *> ((x :) <$> sepEndBy p sep)) <|> pure [x]

-- | Zero or more @p@, each followed by @sep@.
endBy :: Alternative f => f a -> f sep -> f [a]
endBy p sep = many (p <* sep)

-- | @manyTill p end@ parses @p@ repeatedly until @end@ succeeds.
manyTill :: Alternative f => f a -> f end -> f [a]
manyTill p end = go
  where
    go = ([] <$ end) <|> ((:) <$> p <*> go)

-- | One or more @p@ separated by left-associative operators:
-- @10 - 3 - 2@ parses as @(10 - 3) - 2@. This is how left recursion in a
-- grammar (which would loop forever in a recursive-descent parser) is
-- expressed as iteration.
chainl1 :: (Alternative f, Monad f) => f a -> f (a -> a -> a) -> f a
chainl1 p op = p >>= rest
  where
    rest x = (do f <- op; y <- p; rest (f x y)) <|> pure x

-- | One or more @p@ separated by right-associative operators:
-- @2 ^ 3 ^ 2@ parses as @2 ^ (3 ^ 2)@.
chainr1 :: (Alternative f, Monad f) => f a -> f (a -> a -> a) -> f a
chainr1 p op = p >>= rest
  where
    rest x = (do f <- op; y <- chainr1 p op; pure (f x y)) <|> pure x

-- | 'chainl1' that returns a default for zero occurrences.
chainl :: (Alternative f, Monad f) => f a -> f (a -> a -> a) -> a -> f a
chainl p op x = chainl1 p op <|> pure x
