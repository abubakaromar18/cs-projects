-- | @pc@: a small command-line front end for the JSON parser and calculator.
module Main (main) where

import System.Environment (getArgs)
import System.Exit (exitFailure)
import System.IO

import Calc (calculate)
import Json (JSON, encode, pretty)
import Json.Parser (parseJSON)
import Json.Path (parsePath, select)
import Parser.Core (prettyError)

usage :: String
usage =
  unlines
    [ "usage:"
    , "  pc fmt   [FILE]        pretty-print JSON (stdin if no FILE)"
    , "  pc min   [FILE]        minify JSON"
    , "  pc check [FILE]        validate JSON; exit 1 with a located error if invalid"
    , "  pc get PATH [FILE]     print the values at a path, e.g. '.items[*].name'"
    , "  pc calc EXPR           evaluate an arithmetic expression, e.g. '2^10 - 3!'"
    ]

main :: IO ()
main = do
  mapM_ (`hSetEncoding` utf8) [stdin, stdout, stderr]
  args <- getArgs
  case args of
    ["fmt"] -> withJSON Nothing (putStrLn . pretty)
    ["fmt", f] -> withJSON (Just f) (putStrLn . pretty)
    ["min"] -> withJSON Nothing (putStrLn . encode)
    ["min", f] -> withJSON (Just f) (putStrLn . encode)
    ["check"] -> withJSON Nothing (const (putStrLn "valid JSON"))
    ["check", f] -> withJSON (Just f) (const (putStrLn "valid JSON"))
    ("get" : p : rest) | length rest <= 1 -> do
      path <- either (die' . prettyError p) pure (parsePath p)
      withJSON (headMay rest) (mapM_ (putStrLn . pretty) . select path)
    ("calc" : ws@(_ : _)) ->
      either die' (putStrLn . showNumber) (calculate (unwords ws))
    _ -> hPutStr stderr usage >> exitFailure
  where
    headMay xs = case xs of
      (x : _) -> Just x
      []      -> Nothing

-- | Read JSON from a file (or stdin), parse it, and hand it on, or print
-- the error with the offending line and a caret.
withJSON :: Maybe FilePath -> (JSON -> IO ()) -> IO ()
withJSON source k = do
  (name, src) <- case source of
    Nothing -> (,) "<stdin>" <$> getContents
    Just f  -> do
      h <- openFile f ReadMode
      hSetEncoding h utf8
      (,) f <$> hGetContents h
  case parseJSON src of
    Right v -> k v
    Left e  -> die' (name ++ ": " ++ prettyError src e)

-- | Integral results print without a trailing ".0".
showNumber :: Double -> String
showNumber x
  | x == fromInteger r && abs x < 1e15 = show r
  | otherwise = show x
  where
    r = round x :: Integer

die' :: String -> IO a
die' msg = hPutStrLn stderr msg >> exitFailure
