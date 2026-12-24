-- | The core of the parser-combinator library: the 'Parser' type, its
-- instances, and the handful of primitives everything else is built from.
--
-- The design follows Leijen & Meijer's /Parsec/ paper ("Parsec: Direct Style
-- Monadic Parser Combinators For The Real World", 2001):
--
--   * Every reply records whether the parser __consumed__ input. Choice
--     ('<|>') only tries its right-hand side when the left-hand side failed
--     /without/ consuming anything. This gives predictive, LL(1)-style
--     parsing by default (no accidental exponential backtracking, no space
--     leak holding the whole input), and 'try' opts back into backtracking
--     where a grammar needs more lookahead.
--
--   * Every reply also carries a 'ParseError' describing what /could/ have
--     been accepted at the furthest position reached. Errors from
--     alternatives that failed at the same position are merged, which is how
--     messages like @expecting ',' or ']'@ come out without any extra work
--     from the grammar author.
module Parser.Core
  ( -- * Types
    Parser
  , Pos (..)
  , ParseError (..)
    -- * Running parsers
  , runParser
  , parseFull
    -- * Primitives
  , satisfy
  , string
  , eof
  , try
  , lookAhead
  , notFollowedBy
  , label
  , (<?>)
  , unexpected
  , getPos
  , getInput
    -- * Error reporting
  , formatError
  , prettyError
  ) where

import Control.Applicative (Alternative (..))
import Control.Monad (MonadPlus, ap)
import Data.List (intercalate, isPrefixOf, nub)

-- ---------------------------------------------------------------------------
-- Positions

-- | A 1-based line/column position in the input.
data Pos = Pos
  { posLine :: !Int
  , posCol  :: !Int
  } deriving (Eq, Ord, Show)

initialPos :: Pos
initialPos = Pos 1 1

-- | Move a position past one character.
advance :: Pos -> Char -> Pos
advance (Pos l _) '\n' = Pos (l + 1) 1
advance (Pos l c) _    = Pos l (c + 1)

-- ---------------------------------------------------------------------------
-- Errors

-- | A parse error: where it happened, what was found, and what would have
-- been accepted instead.
data ParseError = ParseError
  { errPos        :: !Pos
  , errUnexpected :: Maybe String  -- ^ the offending token, e.g. @'x'@
  , errExpected   :: [String]      -- ^ labels of what would have been accepted
  , errMessages   :: [String]      -- ^ free-form messages from 'fail'
  } deriving (Eq, Show)

-- | An error that says nothing; the identity of 'mergeError' at its position.
unknownError :: Pos -> ParseError
unknownError p = ParseError p Nothing [] []

-- | Combine two errors. The one that got further into the input wins, since
-- it is almost always the more useful message; at the same position their
-- expectations are unioned.
mergeError :: ParseError -> ParseError -> ParseError
mergeError e1 e2 = case compare (errPos e1) (errPos e2) of
  GT -> e1
  LT -> e2
  EQ -> ParseError
          (errPos e1)
          (maybe (errUnexpected e2) Just (errUnexpected e1))
          (nub (errExpected e1 ++ errExpected e2))
          (nub (errMessages e1 ++ errMessages e2))

-- ---------------------------------------------------------------------------
-- The parser type

-- | Remaining input plus where we are in it.
data State = State
  { stInput :: String
  , stPos   :: !Pos
  }

-- | Did the parser consume any input?
data Consumed = Consumed | Empty
  deriving (Eq)

-- | A successful reply keeps the error so later failures at the same
-- position can say what /else/ would have been accepted here.
data Reply a
  = Ok a !State ParseError
  | Error ParseError

-- | A parser of values of type @a@ over 'String' input.
newtype Parser a = Parser { unParser :: State -> (Consumed, Reply a) }

mergeReply :: ParseError -> Reply a -> Reply a
mergeReply e1 (Ok x s e2) = Ok x s (mergeError e1 e2)
mergeReply e1 (Error e2)  = Error (mergeError e1 e2)

instance Functor Parser where
  fmap f (Parser p) = Parser $ \s -> case p s of
    (c, Ok x s' e) -> (c, Ok (f x) s' e)
    (c, Error e)   -> (c, Error e)

instance Applicative Parser where
  pure x = Parser $ \s -> (Empty, Ok x s (unknownError (stPos s)))
  (<*>)  = ap

instance Monad Parser where
  Parser p >>= f = Parser $ \s -> case p s of
    (c, Error e) -> (c, Error e)
    (c1, Ok x s' e1) -> case unParser (f x) s' of
      -- The continuation consumed nothing: the overall result consumed iff
      -- the first part did, and both parts' expectations still apply.
      (Empty, r)    -> (c1, mergeReply e1 r)
      (Consumed, r) -> (Consumed, r)

instance MonadFail Parser where
  fail msg = Parser $ \s -> (Empty, Error (ParseError (stPos s) Nothing [] [msg]))

instance Alternative Parser where
  empty = Parser $ \s -> (Empty, Error (unknownError (stPos s)))

  -- | Predictive choice: try @q@ only if @p@ failed without consuming input.
  Parser p <|> Parser q = Parser $ \s -> case p s of
    (Empty, Error e1) -> case q s of
      (Empty, r) -> (Empty, mergeReply e1 r)
      consumed   -> consumed
    other -> other

  -- | A strict accumulating loop, so long repetitions run in constant stack.
  many p = Parser $ \s -> go [] Empty s (unknownError (stPos s))
    where
      go acc c st err = case unParser p st of
        (Empty, Error e)       -> (c, Ok (reverse acc) st (mergeError err e))
        (Consumed, Error e)    -> (Consumed, Error e)
        (Empty, Ok {})         ->
          error "Parser.Core.many: the argument parser accepts empty input, \
                \which would loop forever"
        (Consumed, Ok x st' e) -> go (x : acc) Consumed st' e

  some p = (:) <$> p <*> many p

instance MonadPlus Parser

-- ---------------------------------------------------------------------------
-- Running

-- | Run a parser on some input. Trailing input is allowed; see 'parseFull'.
runParser :: Parser a -> String -> Either ParseError a
runParser p input = case unParser p (State input initialPos) of
  (_, Ok x _ _) -> Right x
  (_, Error e)  -> Left e

-- | Run a parser and require that it consumes the whole input.
parseFull :: Parser a -> String -> Either ParseError a
parseFull p = runParser (p <* eof)

-- ---------------------------------------------------------------------------
-- Primitives

showToken :: String -> String
showToken []      = "end of input"
showToken (c : _) = show c

-- | Accept one character satisfying the predicate. It reports no expectation
-- of its own; wrap it in 'label' to name what it accepts.
satisfy :: (Char -> Bool) -> Parser Char
satisfy ok = Parser $ \(State inp pos) -> case inp of
  (c : cs) | ok c ->
    let pos' = advance pos c
     in (Consumed, Ok c (State cs pos') (unknownError pos'))
  _ -> (Empty, Error (ParseError pos (Just (showToken inp)) [] []))

-- | Match an exact string. Unlike Parsec's @string@ this is atomic: on a
-- partial match it fails without consuming, so no 'try' is needed around it.
string :: String -> Parser String
string s = Parser $ \st@(State inp pos) ->
  if s `isPrefixOf` inp
    then
      let pos' = foldl advance pos s
       in ( if null s then Empty else Consumed
          , Ok s (State (drop (length s) inp) pos') (unknownError pos') )
    else
      let found | null inp  = "end of input"
                | otherwise = show (take (max 1 (length s)) inp)
       in (Empty, Error (ParseError (stPos st) (Just found) [show s] []))

-- | Succeed only at the end of the input.
eof :: Parser ()
eof = Parser $ \s@(State inp pos) -> case inp of
  [] -> (Empty, Ok () s (unknownError pos))
  _  -> (Empty, Error (ParseError pos (Just (showToken inp)) ["end of input"] []))

-- | Backtracking: if @p@ fails after consuming input, pretend it consumed
-- nothing so an enclosing '<|>' can try its next alternative.
try :: Parser a -> Parser a
try (Parser p) = Parser $ \s -> case p s of
  (Consumed, Error e) -> (Empty, Error e)
  other               -> other

-- | Run @p@ and return its result without consuming any input.
lookAhead :: Parser a -> Parser a
lookAhead (Parser p) = Parser $ \s -> case p s of
  (_, Ok x _ _) -> (Empty, Ok x s (unknownError (stPos s)))
  (c, Error e)  -> (c, Error e)

-- | Succeed (consuming nothing) only if @p@ would fail here.
notFollowedBy :: Parser a -> Parser ()
notFollowedBy (Parser p) = Parser $ \s -> case p s of
  (_, Ok {}) ->
    (Empty, Error (ParseError (stPos s) (Just (showToken (stInput s))) [] []))
  (_, Error _) -> (Empty, Ok () s (unknownError (stPos s)))

-- | Name what a parser accepts. If it fails (or stops) without consuming
-- input, the error's low-level expectations are replaced by this name, so a
-- grammar can say @expecting number@ instead of @expecting '-' or digit@.
label :: String -> Parser a -> Parser a
label name (Parser p) = Parser $ \s -> case p s of
  (Empty, Error e) -> (Empty, Error (relabel s e))
  (Empty, Ok x s' e)
    | null (errExpected e) -> (Empty, Ok x s' e)
    | otherwise            -> (Empty, Ok x s' (relabel s e))
  other -> other
  where
    -- Only relabel errors at the starting position; one that a 'try' let
    -- through from deeper inside is more specific than the label.
    relabel s e
      | errPos e == stPos s = e { errExpected = [name] }
      | otherwise           = e

infix 0 <?>

-- | Infix 'label': @digit '<?>' "digit"@.
(<?>) :: Parser a -> String -> Parser a
(<?>) = flip label

-- | Fail with an "unexpected ..." message at the current position.
unexpected :: String -> Parser a
unexpected what = Parser $ \s -> (Empty, Error (ParseError (stPos s) (Just what) [] []))

-- | The current position.
getPos :: Parser Pos
getPos = Parser $ \s -> (Empty, Ok (stPos s) s (unknownError (stPos s)))

-- | The remaining input (handy for debugging and for nested parsers).
getInput :: Parser String
getInput = Parser $ \s -> (Empty, Ok (stInput s) s (unknownError (stPos s)))

-- ---------------------------------------------------------------------------
-- Error formatting

-- | A multi-line, human-readable description of an error.
formatError :: ParseError -> String
formatError (ParseError (Pos l c) unexp expd msgs) =
  intercalate "\n" $
    ("line " ++ show l ++ ", column " ++ show c ++ ":")
      : body
  where
    body
      | null details = ["  unknown parse error"]
      | otherwise    = details
    details =
      [ "  unexpected " ++ u | Just u <- [unexp] ]
        ++ [ "  expecting " ++ orList expd | not (null expd) ]
        ++ map ("  " ++) msgs

-- | Like 'formatError', but also quotes the offending source line with a
-- caret under the error column.
prettyError :: String -> ParseError -> String
prettyError src e =
  formatError e ++ "\n" ++ gutter ++ " |\n" ++ lineNo ++ " | " ++ srcLine ++ "\n"
    ++ gutter ++ " | " ++ replicate (posCol (errPos e) - 1) ' ' ++ "^"
  where
    l       = posLine (errPos e)
    srcLine = case drop (l - 1) (lines src) of
      (x : _) -> x
      []      -> ""
    lineNo  = show l
    gutter  = replicate (length lineNo) ' '

-- | @["a","b","c"]@ becomes @"a, b or c"@.
orList :: [String] -> String
orList []  = ""
orList [x] = x
orList xs  = intercalate ", " (init xs) ++ " or " ++ last xs
