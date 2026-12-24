-- | Build an expression parser from a precedence table, in the style of
-- Parsec's @buildExpressionParser@.
--
-- The table is a list of levels, __tightest-binding first__. Each level
-- becomes one layer of a recursive-descent parser whose "term" is the layer
-- below it, which is exactly the classic hand-written
-- @expr -> term -> factor@ layering, generated instead of written out.
module Parser.Expr
  ( Operator (..)
  , makeExprParser
  ) where

import Control.Applicative (many, (<|>))

import Parser.Combinators (choice)
import Parser.Core

-- | One operator at a precedence level.
data Operator a
  = InfixL (Parser (a -> a -> a))  -- ^ left-associative binary operator
  | InfixR (Parser (a -> a -> a))  -- ^ right-associative binary operator
  | InfixN (Parser (a -> a -> a))  -- ^ non-associative (@a < b < c@ is an error)
  | Prefix (Parser (a -> a))       -- ^ unary prefix, e.g. negation
  | Postfix (Parser (a -> a))      -- ^ unary postfix, e.g. factorial

-- | @makeExprParser term table@: an expression parser over @term@.
makeExprParser :: Parser a -> [[Operator a]] -> Parser a
makeExprParser = foldl addLevel

-- | Wrap the parser for tighter-binding expressions in one more level.
addLevel :: Parser a -> [Operator a] -> Parser a
addLevel term ops = do
  x <- termP
  rassoc x <|> lassoc x <|> nassoc x <|> pure x
  where
    rassocOps  = [p | InfixR p <- ops]
    lassocOps  = [p | InfixL p <- ops]
    nassocOps  = [p | InfixN p <- ops]
    prefixOps  = [p | Prefix p <- ops]
    postfixOps = [p | Postfix p <- ops]

    -- An operand at this level: the next level's expression, wrapped in any
    -- number of prefix and postfix operators (@--x@, @3!!@). Postfix
    -- operators bind tighter than prefix ones at the same level.
    termP = do
      pres  <- many (choice prefixOps)
      x     <- term
      posts <- many (choice postfixOps)
      pure (foldr ($) (foldl (flip ($)) x posts) pres)

    -- After the first operand, consume "op operand" pairs. Left
    -- associativity folds as it goes; right associativity recurses first.
    rassoc x = do
      f <- choice rassocOps
      y <- termP >>= \z -> rassoc z <|> pure z
      pure (f x y)

    lassoc x = do
      f <- choice lassocOps
      y <- termP
      let xy = f x y
      lassoc xy <|> pure xy

    nassoc x = do
      f <- choice nassocOps
      y <- termP
      let xy = f x y
      -- Chaining a non-associative operator is ambiguous; reject it.
      (choice nassocOps *> fail "non-associative operator used twice in a row")
        <|> pure xy
