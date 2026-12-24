-- | A calculator: the second worked example, showing 'makeExprParser'
-- turning a precedence table into a parser for an AST.
--
-- Precedence, tightest first:
--
-- > 1. postfix  !            (factorial)
-- > 2. infixr   ^            (2^3^2 = 2^9)
-- > 3. prefix   -  +         (-2^2 = -(2^2))
-- > 4. infixl   *  /  %
-- > 5. infixl   +  -
--
-- Terms are numbers, parenthesised expressions, the constants @pi@ and @e@,
-- and calls such as @sqrt(2)@ or @max(1, 2, 3)@.
module Calc
  ( Expr (..)
  , BinOp (..)
  , parseExpr
  , eval
  , calculate
  ) where

import Control.Applicative ((<|>))

import Parser.Char (spaces)
import Parser.Combinators
import Parser.Core
import Parser.Expr
import Parser.Lexer

data BinOp = Add | Sub | Mul | Div | Mod | Pow
  deriving (Eq, Show)

-- | The abstract syntax tree.
data Expr
  = Lit Double
  | Var String
  | Neg Expr
  | Fact Expr
  | Bin BinOp Expr Expr
  | Call String [Expr]
  deriving (Eq, Show)

-- | Parse a whole expression (surrounding whitespace allowed).
parseExpr :: String -> Either ParseError Expr
parseExpr = runParser (spaces *> expr <* eof)

expr :: Parser Expr
expr = makeExprParser term table <?> "expression"

table :: [[Operator Expr]]
table =
  [ [Postfix (Fact <$ symbol "!")]
  , [InfixR (Bin Pow <$ symbol "^")]
  , [Prefix (Neg <$ symbol "-"), Prefix (id <$ symbol "+")]
  , [InfixL (Bin Mul <$ symbol "*"), InfixL (Bin Div <$ symbol "/"), InfixL (Bin Mod <$ symbol "%")]
  , [InfixL (Bin Add <$ symbol "+"), InfixL (Bin Sub <$ symbol "-")]
  ]

term :: Parser Expr
term = parens expr <|> (Lit <$> float) <|> nameOrCall <?> "term"
  where
    nameOrCall = do
      name <- identifier
      option (Var name) (Call name <$> parens (commaSep expr))

-- | Evaluate, reporting domain errors instead of producing NaN.
eval :: Expr -> Either String Double
eval (Lit x) = Right x
eval (Var "pi") = Right pi
eval (Var "e") = Right (exp 1)
eval (Var v) = Left ("unknown variable: " ++ v)
eval (Neg a) = negate <$> eval a
eval (Fact a) = eval a >>= factorial
eval (Bin op a b) = do
  x <- eval a
  y <- eval b
  binop op x y
eval (Call f args) = mapM eval args >>= call f

binop :: BinOp -> Double -> Double -> Either String Double
binop Add x y = Right (x + y)
binop Sub x y = Right (x - y)
binop Mul x y = Right (x * y)
binop Div _ 0 = Left "division by zero"
binop Div x y = Right (x / y)
binop Mod _ 0 = Left "modulo by zero"
binop Mod x y = Right (x - y * fromIntegral (floor (x / y) :: Integer))
binop Pow x y = Right (x ** y)

factorial :: Double -> Either String Double
factorial x
  | x < 0 || x /= fromIntegral n = Left "factorial needs a non-negative integer"
  | n > 170 = Left "factorial overflows a Double above 170!"
  | otherwise = Right (product [1 .. fromIntegral n])
  where
    n = round x :: Integer

call :: String -> [Double] -> Either String Double
call "sqrt" [x]
  | x < 0 = Left "sqrt of a negative number"
  | otherwise = Right (sqrt x)
call "ln" [x]
  | x <= 0 = Left "ln needs a positive argument"
  | otherwise = Right (log x)
call "abs" [x] = Right (abs x)
call "exp" [x] = Right (exp x)
call "sin" [x] = Right (sin x)
call "cos" [x] = Right (cos x)
call "tan" [x] = Right (tan x)
call "floor" [x] = Right (fromIntegral (floor x :: Integer))
call "ceil" [x] = Right (fromIntegral (ceiling x :: Integer))
call "max" xs@(_ : _) = Right (maximum xs)
call "min" xs@(_ : _) = Right (minimum xs)
call f args
  | f `elem` known = Left ("wrong number of arguments to " ++ f ++ ": " ++ show (length args))
  | otherwise = Left ("unknown function: " ++ f)
  where
    known = ["sqrt", "ln", "abs", "exp", "sin", "cos", "tan", "floor", "ceil", "max", "min"]

-- | Parse and evaluate in one go, rendering parse errors as text.
calculate :: String -> Either String Double
calculate src = either (Left . prettyError src) eval (parseExpr src)
