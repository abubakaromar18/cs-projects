-- | Unit tests (HUnit) and property tests (QuickCheck) for the combinator
-- library, the JSON parser/printer, the path language and the calculator.
module Main (main) where

import Data.Either (isLeft)
import Data.List (isInfixOf)
import System.Exit (exitFailure, exitSuccess)
import Test.HUnit
import Test.QuickCheck

import Calc
import Json
import Json.Parser
import Json.Path
import Parser

-- ---------------------------------------------------------------------------
-- Helpers

-- | Run a parser on the whole input.
p :: Parser a -> String -> Either ParseError a
p = parseFull

-- | Where an error happened, as (line, column).
errAt :: Either ParseError a -> Maybe (Int, Int)
errAt (Left e) = Just (posLine (errPos e), posCol (errPos e))
errAt (Right _) = Nothing

expected :: Either ParseError a -> [String]
expected (Left e) = errExpected e
expected (Right _) = []

assertLeft :: Show a => String -> Either ParseError a -> Assertion
assertLeft msg r = assertBool (msg ++ ": expected failure, got " ++ show r) (isLeft r)

approx :: Double -> Either String Double -> Assertion
approx want got = case got of
  Right x -> assertBool ("expected " ++ show want ++ ", got " ++ show x) (abs (x - want) < 1e-9)
  Left err -> assertFailure ("expected " ++ show want ++ ", got error " ++ err)

-- ---------------------------------------------------------------------------
-- Combinator tests

coreTests :: Test
coreTests =
  "core" ~:
    TestList
      [ "char" ~: p (char 'a') "a" ~?= Right 'a'
      , "string" ~: p (string "let") "let" ~?= Right "let"
      , "string is atomic, so <|> can try the next one" ~:
          p (string "let" <|> string "lex") "lex" ~?= Right "lex"
      , "consumed failure blocks <|>" ~:
          assertLeft "no try" (p ((char 'l' *> char 'e' *> char 't') <|> (char 'l' *> char 'x' *> char 'x')) "lxx")
      , "try restores backtracking" ~:
          p (try (char 'l' *> char 'e' *> char 't') <|> (char 'l' *> char 'x' *> char 'x')) "lxx" ~?= Right 'x'
      , "many" ~: p (many digit) "123" ~?= Right "123"
      , "many accepts zero" ~: p (many digit) "" ~?= Right ""
      , "some rejects zero" ~: assertLeft "some" (p (some digit) "")
      , "many runs in constant stack on long input" ~:
          fmap length (p (many (char 'a')) (replicate 200000 'a')) ~?= Right 200000
      , "sepBy" ~: p (natural `sepBy` symbol ",") "1, 2,3" ~?= Right [1, 2, 3]
      , "sepBy empty" ~: p (natural `sepBy` symbol ",") "" ~?= Right []
      , "sepEndBy allows a trailing separator" ~:
          p (natural `sepEndBy` symbol ";") "1; 2;" ~?= Right [1, 2]
      , "between" ~: p (parens natural) "( 42 )" ~?= Right 42
      , "count" ~: p (count 3 anyChar) "abc" ~?= Right "abc"
      , "manyTill" ~: p (string "<!--" *> manyTill anyChar (string "-->")) "<!-- hi -->" ~?= Right " hi "
      , "chainl1 is left-associative" ~:
          p (chainl1 (fromInteger <$> natural) ((-) <$ symbol "-")) "10 - 3 - 2" ~?= Right (5 :: Integer)
      , "chainr1 is right-associative" ~:
          p (chainr1 (fromInteger <$> natural) ((^) <$ symbol "^")) "2^3^2" ~?= Right (512 :: Integer)
      , "lookAhead consumes nothing" ~:
          p (lookAhead (string "ab") *> string "abc") "abc" ~?= Right "abc"
      , "notFollowedBy" ~:
          assertLeft "keyword prefix" (p (string "let" <* notFollowedBy alphaNum) "letter")
      , "eof rejects trailing input" ~: assertLeft "eof" (p (char 'a') "ab")
      , "fail message is reported" ~:
          fmap errMessages (either Just (const Nothing) (p (fail "boom" :: Parser ()) "")) ~?= Just ["boom"]
      , "positions count lines and columns" ~:
          errAt (p (many (char 'a' <|> char '\n')) "aa\naXa") ~?= Just (2, 2)
      , "label replaces expectations" ~:
          expected (p (digit <?> "a number") "x") ~?= ["a number"]
      , "alternatives merge their expectations" ~:
          expected (p (char 'a' <|> char 'b' <|> char 'c') "z") ~?= ["'a'", "'b'", "'c'"]
      , "furthest error wins" ~:
          errAt (p (try (string "ab" *> char 'c') <|> char 'x') "abd") ~?= Just (1, 3)
      , "formatError mentions what was expected" ~:
          case p (char 'a' <|> char 'b') "z" of
            Left e -> assertBool (formatError e) ("expecting 'a' or 'b'" `isInfixOf` formatError e)
            Right _ -> assertFailure "should fail"
      , "prettyError draws a caret under the column" ~:
          case p (string "hello" *> spaces *> string "world") "hello wurld" of
            Left e -> assertBool (prettyError "hello wurld" e)
                        ("| hello wurld\n  |       ^" `isInfixOf` prettyError "hello wurld" e)
            Right _ -> assertFailure "should fail"
      , "non-associative operator" ~:
          p (makeExprParser natural [[InfixN ((\a b -> if a < b then 1 else 0) <$ symbol "<")]]) "1 < 2" ~?= Right 1
      , "non-associative operator cannot chain" ~:
          assertLeft "1<2<3" (p (makeExprParser natural [[InfixN ((\a b -> if a < b then 1 else 0) <$ symbol "<")]]) "1 < 2 < 3")
      , "identifier" ~: p identifier "foo_1 " ~?= Right "foo_1"
      , "float" ~: p float "6.02e23" ~?= Right 6.02e23
      ]

-- ---------------------------------------------------------------------------
-- JSON tests

parsesTo :: String -> JSON -> Test
parsesTo src v = show src ~: parseJSON src ~?= Right v

rejects :: String -> Test
rejects src = ("rejects " ++ show src) ~: assertLeft src (parseJSON src)

jsonTests :: Test
jsonTests =
  "json" ~:
    TestList
      [ "null" `parsesTo` JNull
      , " true " `parsesTo` JBool True
      , "false" `parsesTo` JBool False
      , "0" `parsesTo` JNumber 0
      , "-12" `parsesTo` JNumber (-12)
      , "3.25" `parsesTo` JNumber 3.25
      , "1e3" `parsesTo` JNumber 1000
      , "-2.5E-2" `parsesTo` JNumber (-0.025)
      , "1e+2" `parsesTo` JNumber 100
      , "1e400" `parsesTo` JNumber (1 / 0)
      , "1e-999999999" `parsesTo` JNumber 0
      , "\"hi\"" `parsesTo` JString "hi"
      , "\"a\\\"b\\\\c\\/d\\n\\t\"" `parsesTo` JString "a\"b\\c/d\n\t"
      , "\"caf\\u00e9\"" `parsesTo` JString "café"
      , "\"\\ud83d\\ude00\"" `parsesTo` JString "\x1F600"
      , "\"日本語\"" `parsesTo` JString "日本語"
      , "[]" `parsesTo` JArray []
      , "[1, [2, []], {}]" `parsesTo` JArray [JNumber 1, JArray [JNumber 2, JArray []], JObject []]
      , "{\"a\": 1, \"b\": [true, null]}"
          `parsesTo` JObject [("a", JNumber 1), ("b", JArray [JBool True, JNull])]
      , "{\"k\":1,\"k\":2}" `parsesTo` JObject [("k", JNumber 1), ("k", JNumber 2)]
      , " \n\t{ \"x\" :\r\n 1 } \n" `parsesTo` JObject [("x", JNumber 1)]
      , rejects ""
      , rejects "   "
      , rejects "[1, 2,]"
      , rejects "{\"a\": 1,}"
      , rejects "01"
      , rejects "1."
      , rejects ".5"
      , rejects "+1"
      , rejects "'single'"
      , rejects "{a: 1}"
      , rejects "\"unterminated"
      , rejects "\"tab\there\""
      , rejects "\"\\x\""
      , rejects "\"\\ud83d\""
      , rejects "\"\\ude00\""
      , rejects "nul"
      , rejects "true false"
      , rejects "[1 2]"
      , rejects "// comment\n1"
      , "error location of a missing comma" ~:
          errAt (parseJSON "{\n  \"a\": 1\n  \"b\": 2\n}") ~?= Just (3, 3)
      , "missing comma error says what it wanted" ~:
          expected (parseJSON "[1 2]") ~?= ["','", "']'"]
      , "trailing comma error asks for a value" ~:
          expected (parseJSON "[1,]") ~?= ["JSON value"]
      , "trailing comma in object asks for a key" ~:
          expected (parseJSON "{\"a\":1,}") ~?= ["object key (a string)"]
      , "encode" ~:
          encode (JObject [("a", JArray [JNumber 1, JNumber 2.5]), ("b", JString "x\"y"), ("c", JNull)])
            ~?= "{\"a\":[1,2.5],\"b\":\"x\\\"y\",\"c\":null}"
      , "encode escapes control characters" ~: encode (JString "\1\n") ~?= "\"\\u0001\\n\""
      , "encode non-finite numbers as null" ~: encode (JNumber (1 / 0)) ~?= "null"
      , "pretty" ~:
          pretty (JObject [("a", JArray [JNumber 1, JObject []]), ("b", JBool False)])
            ~?= "{\n  \"a\": [\n    1,\n    {}\n  ],\n  \"b\": false\n}"
      ]

-- ---------------------------------------------------------------------------
-- Path tests

doc :: JSON
doc = either (error . show) id $ parseJSON
  "{\"store\": {\"books\": [{\"title\": \"SICP\", \"year\": 1985},\
  \                       {\"title\": \"TAPL\", \"year\": 2002}],\
  \            \"open hours\": \"9-5\"}}"

query :: String -> [JSON]
query src = either (error . show) (`select` doc) (parsePath src)

pathTests :: Test
pathTests =
  "path" ~:
    TestList
      [ "root" ~: query "." ~?= [doc]
      , "key chain" ~: query ".store.books[0].title" ~?= [JString "SICP"]
      , "negative index" ~: query ".store.books[-1].year" ~?= [JNumber 2002]
      , "wildcard" ~: query ".store.books[*].title" ~?= [JString "SICP", JString "TAPL"]
      , "quoted key" ~: query ".store[\"open hours\"]" ~?= [JString "9-5"]
      , "missing key gives nothing" ~: query ".store.nope" ~?= []
      , "out of range gives nothing" ~: query ".store.books[5]" ~?= []
      , "bad path is a parse error" ~: assertLeft "path" (parsePath ".store[")
      ]

-- ---------------------------------------------------------------------------
-- Calculator tests

calcTests :: Test
calcTests =
  "calc" ~:
    TestList
      [ "precedence" ~: approx 7 (calculate "1 + 2 * 3")
      , "parentheses" ~: approx 9 (calculate "(1 + 2) * 3")
      , "left-assoc subtraction" ~: approx 5 (calculate "10 - 3 - 2")
      , "left-assoc division" ~: approx 2 (calculate "16 / 4 / 2")
      , "right-assoc power" ~: approx 512 (calculate "2 ^ 3 ^ 2")
      , "unary minus binds looser than ^" ~: approx (-4) (calculate "-2^2")
      , "double negative" ~: approx 3 (calculate "1 - -2")
      , "stacked prefix operators" ~: approx 2 (calculate "--2")
      , "factorial" ~: approx 720 (calculate "3!!")
      , "factorial binds tighter than ^" ~: approx 36 (calculate "3!^2")
      , "modulo" ~: approx 1 (calculate "7 % 3")
      , "functions" ~: approx 5 (calculate "sqrt(9) + max(1, 2, 0)")
      , "constants" ~: approx (2 * pi) (calculate "2 * pi")
      , "nested calls" ~: approx 3 (calculate "abs(floor(-2.5))")
      , "AST shape" ~:
          parseExpr "1 + 2 * x" ~?= Right (Bin Add (Lit 1) (Bin Mul (Lit 2) (Var "x")))
      , "division by zero" ~: calculate "1 / (2 - 2)" ~?= Left "division by zero"
      , "unknown function" ~: calculate "foo(1)" ~?= Left "unknown function: foo"
      , "arity" ~: calculate "sqrt(1, 2)" ~?= Left "wrong number of arguments to sqrt: 2"
      , "bad factorial" ~: calculate "2.5!" ~?= Left "factorial needs a non-negative integer"
      , "incomplete expression" ~: assertLeft "1 +" (parseExpr "1 +")
      , "unbalanced parens" ~: assertLeft "(1" (parseExpr "(1 + 2")
      ]

-- ---------------------------------------------------------------------------
-- Properties

-- | Random JSON documents of bounded size.
genJSON :: Int -> Gen JSON
genJSON n
  | n <= 1 = scalar
  | otherwise =
      frequency
        [ (3, scalar)
        , (1, JArray <$> listOf' (genJSON (n `div` 3)))
        , (1, JObject <$> listOf' ((,) <$> genStr <*> genJSON (n `div` 3)))
        ]
  where
    scalar =
      oneof
        [ pure JNull
        , JBool <$> arbitrary
        , JNumber <$> genNumber
        , JString <$> genStr
        ]
    listOf' g = choose (0, 4) >>= (`vectorOf` g)

-- | Finite doubles, including integers and awkward magnitudes.
genNumber :: Gen Double
genNumber =
  oneof
    [ fromInteger <$> arbitrary
    , arbitrary `suchThat` (\x -> not (isNaN x || isInfinite x))
    , (\m e -> m * 10 ^^ (e :: Int)) <$> arbitrary <*> choose (-300, 300)
    ]
    `suchThat` (\x -> not (isNaN x || isInfinite x))

-- | Strings that exercise escaping: quotes, backslashes, control
-- characters and non-ASCII text.
genStr :: Gen String
genStr = listOf (frequency [(6, choose ('a', 'z')), (1, elements "\"\\/\n\t\r\b\f\0\31 é日\x1F600"), (1, arbitrary)])

newtype AnyJSON = AnyJSON JSON deriving (Show)

instance Arbitrary AnyJSON where
  arbitrary = AnyJSON <$> sized (genJSON . max 1)

prop_encodeRoundTrip :: AnyJSON -> Bool
prop_encodeRoundTrip (AnyJSON v) = parseJSON (encode v) == Right v

prop_prettyRoundTrip :: AnyJSON -> Bool
prop_prettyRoundTrip (AnyJSON v) = parseJSON (pretty v) == Right v

-- | Formatting is idempotent: pretty . parse . pretty == pretty.
prop_prettyIdempotent :: AnyJSON -> Bool
prop_prettyIdempotent (AnyJSON v) = fmap pretty (parseJSON (pretty v)) == Right (pretty v)

-- | Any input that parses is accepted with extra JSON whitespace around it.
prop_whitespaceInsensitive :: AnyJSON -> Property
prop_whitespaceInsensitive (AnyJSON v) =
  forAll (listOf (elements " \t\r\n")) $ \pad ->
    parseJSON (pad ++ encode v ++ pad) == Right v

-- | Truncating a valid non-scalar document always yields a parse error,
-- never a wrong value (the parser never silently accepts a prefix).
prop_truncationRejected :: AnyJSON -> Property
prop_truncationRejected (AnyJSON v) =
  let s = encode v
   in length s > 1 && isContainer v ==> forAll (choose (1, length s - 1)) $ \k ->
        isLeft (parseJSON (take k s))
  where
    isContainer (JArray _) = True
    isContainer (JObject _) = True
    isContainer _ = False

-- | Monad laws, observed through parse results on random input.
prop_leftIdentity :: Char -> String -> Bool
prop_leftIdentity c s = runParser (pure c >>= k) s == runParser (k c) s
  where
    k x = (x :) <$> many (char x)

prop_associativity :: String -> Bool
prop_associativity s =
  runParser ((anyChar >>= f) >>= g) s == runParser (anyChar >>= (\x -> f x >>= g)) s
  where
    f x = (\y -> [x, y]) <$> (anyChar <|> pure '-')
    g xs = (xs ++) <$> many letter

-- | sepBy inverts intercalate.
prop_sepBy :: [Positive Integer] -> Bool
prop_sepBy ns =
  let xs = map getPositive ns
      src = foldr1' (\a b -> a ++ "," ++ b) (map show xs)
   in parseFull (natural `sepBy` symbol ",") src == Right xs
  where
    foldr1' _ [] = ""
    foldr1' f ys = foldr1 f ys

-- | The calculator agrees with Haskell's own arithmetic on + - *.
prop_calcMatchesHaskell :: [Small Int] -> Property
prop_calcMatchesHaskell xs0 =
  not (null xs0) ==> forAll (vectorOf (length xs0 - 1) (elements "+-*")) $ \ops ->
    let xs = map (abs . getSmall) xs0
        src = concat (show (head xs) : zipWith (\o x -> [' ', o, ' '] ++ show x) ops (tail xs))
     in calculate src == Right (fromIntegral (reference xs ops))
  where
    -- Evaluate with * before + and -, left to right.
    reference :: [Int] -> String -> Integer
    reference xs ops =
      let (ts, addOps) = terms (map toInteger xs) ops
       in foldl (\acc (o, t) -> if o == '+' then acc + t else acc - t) (head ts) (zip addOps (tail ts))
    terms (x : xs) ops = go x xs ops
      where
        go acc (y : ys) ('*' : os) = go (acc * y) ys os
        go acc (y : ys) (o : os) = let (ts, as) = go y ys os in (acc : ts, o : as)
        go acc _ _ = ([acc], [])
    terms [] _ = ([], [])

main :: IO ()
main = do
  counts <- runTestTT (TestList [coreTests, jsonTests, pathTests, calcTests])
  let props =
        [ ("encode/parse round trip", property prop_encodeRoundTrip)
        , ("pretty/parse round trip", property prop_prettyRoundTrip)
        , ("pretty is idempotent", property prop_prettyIdempotent)
        , ("whitespace insensitive", property prop_whitespaceInsensitive)
        , ("truncated documents are rejected", property prop_truncationRejected)
        , ("monad left identity", property prop_leftIdentity)
        , ("monad associativity", property prop_associativity)
        , ("sepBy inverts intercalate", property prop_sepBy)
        , ("calculator matches Haskell arithmetic", property prop_calcMatchesHaskell)
        ]
  results <- mapM (\(name, pr) -> putStrLn ("prop: " ++ name) >> quickCheckResult (withMaxSuccess 500 pr)) props
  if errors counts + failures counts == 0 && all isSuccess results
    then putStrLn "All tests passed." >> exitSuccess
    else exitFailure
