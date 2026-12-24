-- | Convenience module: import this to get the whole library.
--
-- > import Parser
-- >
-- > pairs :: Parser [(String, Integer)]
-- > pairs = commaSep ((,) <$> identifier <* symbol "=" <*> natural)
-- >
-- > >>> parseFull (spaces *> pairs) "a = 1, b = 2"
-- > Right [("a",1),("b",2)]
module Parser
  ( module Parser.Core
  , module Parser.Char
  , module Parser.Combinators
  , module Parser.Lexer
  , module Parser.Expr
  , Alternative (..)
  ) where

import Control.Applicative (Alternative (..))

import Parser.Char
import Parser.Combinators
import Parser.Core
import Parser.Expr
import Parser.Lexer
