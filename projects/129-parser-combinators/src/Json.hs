-- | The JSON value type and its serialisers (compact and pretty-printed).
-- Parsing lives in "Json.Parser"; querying in "Json.Path".
module Json
  ( JSON (..)
  , encode
  , pretty
  , encodeString
  , encodeNumber
  ) where

import Data.Char (ord)
import Data.List (intercalate)
import Numeric (showHex)

-- | A JSON document. Objects keep their keys in source order (and keep
-- duplicates), so formatting a file never reorders it.
data JSON
  = JNull
  | JBool Bool
  | JNumber Double
  | JString String
  | JArray [JSON]
  | JObject [(String, JSON)]
  deriving (Eq, Show)

-- | Compact serialisation with no whitespace.
encode :: JSON -> String
encode v = go v ""
  where
    go JNull         = showString "null"
    go (JBool b)     = showString (if b then "true" else "false")
    go (JNumber n)   = showString (encodeNumber n)
    go (JString s)   = showString (encodeString s)
    go (JArray xs)   = showChar '[' . commas (map go xs) . showChar ']'
    go (JObject kvs) = showChar '{' . commas (map member kvs) . showChar '}'
    member (k, x)    = showString (encodeString k) . showChar ':' . go x
    commas []        = id
    commas (s : ss)  = s . foldr (\t acc -> showChar ',' . t . acc) id ss

-- | Human-friendly serialisation, two-space indent, one member per line.
-- Empty arrays and objects stay on one line.
pretty :: JSON -> String
pretty = go 0
  where
    go _ (JArray [])  = "[]"
    go _ (JObject []) = "{}"
    go i (JArray xs)  = block i '[' ']' (map (go (i + 1)) xs)
    go i (JObject kvs) =
      block i '{' '}' [encodeString k ++ ": " ++ go (i + 1) x | (k, x) <- kvs]
    go _ scalar = encode scalar

    block i open close items =
      [open] ++ "\n"
        ++ intercalate ",\n" (map (indent (i + 1) ++) items)
        ++ "\n" ++ indent i ++ [close]

    indent n = replicate (2 * n) ' '

-- | A JSON string literal, escaping quotes, backslashes and control
-- characters. Other characters (including non-ASCII) are written as-is.
encodeString :: String -> String
encodeString s = '"' : concatMap esc s ++ "\""
  where
    esc '"'  = "\\\""
    esc '\\' = "\\\\"
    esc '\n' = "\\n"
    esc '\r' = "\\r"
    esc '\t' = "\\t"
    esc '\b' = "\\b"
    esc '\f' = "\\f"
    esc c
      | ord c < 0x20 = "\\u" ++ pad4 (showHex (ord c) "")
      | otherwise    = [c]
    pad4 h = replicate (4 - length h) '0' ++ h

-- | Numbers: integral values print without a fraction (@3@, not @3.0@);
-- others use Haskell's shortest round-tripping representation, which is
-- valid JSON (@1.5e-2@). JSON has no NaN or Infinity, so those become
-- @null@, as JavaScript's @JSON.stringify@ does.
encodeNumber :: Double -> String
encodeNumber n
  | isNaN n || isInfinite n = "null"
  | n == fromInteger r && abs n < 1e15 = show r
  | otherwise = show n
  where
    r = round n :: Integer
