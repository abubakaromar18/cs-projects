-- | Reading and writing patterns, plus a small library of famous ones.
--
-- Two common text formats are supported:
--
-- * Plaintext (@.cells@): one line per row, @O@ or @*@ for live cells,
--   @.@ for dead cells, and @!@ comment lines.
--
-- * Run Length Encoded (@.rle@): the format used by most Life software, e.g.
--   @x = 3, y = 3, rule = B3/S23@ followed by @bo$2bo$3o!@.
module Patterns
  ( NamedPattern (..)
  , library
  , lookupPattern
  , parsePlaintext
  , renderPlaintext
  , parseRLE
  , renderRLE
  , parsePatternFile
  ) where

import Data.Char (isDigit, isSpace, toLower)
import Data.List (find, group, isPrefixOf, isSuffixOf)
import qualified Data.Set as Set

import Life

data NamedPattern = NamedPattern
  { patName        :: String
  , patDescription :: String
  , patRule        :: Rule
  , patBoard       :: Board
  }

-- | Built-in patterns, stored as plaintext so they are easy to read here.
library :: [NamedPattern]
library =
  [ mk "glider" "smallest spaceship, moves diagonally every 4 generations"
      [ ".O."
      , "..O"
      , "OOO" ]
  , mk "blinker" "period-2 oscillator"
      [ "OOO" ]
  , mk "block" "the most common still life"
      [ "OO"
      , "OO" ]
  , mk "beacon" "period-2 oscillator made of two blocks"
      [ "OO.."
      , "O..."
      , "...O"
      , "..OO" ]
  , mk "toad" "period-2 oscillator"
      [ ".OOO"
      , "OOO." ]
  , mk "pulsar" "period-3 oscillator with four-fold symmetry"
      [ "..OOO...OOO.."
      , "............."
      , "O....O.O....O"
      , "O....O.O....O"
      , "O....O.O....O"
      , "..OOO...OOO.."
      , "............."
      , "..OOO...OOO.."
      , "O....O.O....O"
      , "O....O.O....O"
      , "O....O.O....O"
      , "............."
      , "..OOO...OOO.." ]
  , mk "pentadecathlon" "period-15 oscillator"
      [ "..O....O.."
      , "OO.OOOO.OO"
      , "..O....O.." ]
  , mk "lwss" "lightweight spaceship, moves 2 cells left every 4 generations"
      [ ".O..O"
      , "O...."
      , "O...O"
      , "OOOO." ]
  , mk "r-pentomino" "5 cells that take 1103 generations to settle"
      [ ".OO"
      , "OO."
      , ".O." ]
  , mk "diehard" "vanishes completely after 130 generations"
      [ "......O."
      , "OO......"
      , ".O...OOO" ]
  , mk "acorn" "7 cells that grow for 5206 generations"
      [ ".O....."
      , "...O..."
      , "OO..OOO" ]
  , mk "gosper-gun" "Gosper glider gun: emits a glider every 30 generations"
      [ "........................O..........."
      , "......................O.O..........."
      , "............OO......OO............OO"
      , "...........O...O....OO............OO"
      , "OO........O.....O...OO.............."
      , "OO........O...O.OO....O.O..........."
      , "..........O.....O.......O..........."
      , "...........O...O...................."
      , "............OO......................" ]
  , (mk "replicator" "HighLife (B36/S23) self-replicator"
      [ "..OOO"
      , ".O..O"
      , "O...O"
      , "O..O."
      , "OOO.." ]) { patRule = highLife }
  ]
  where
    mk name desc rows = NamedPattern name desc conway (plainRows rows)

-- | Case-insensitive lookup in the built-in library.
lookupPattern :: String -> Maybe NamedPattern
lookupPattern name = find ((== map toLower name) . patName) library

plainRows :: [String] -> Board
plainRows rows = fromList
  [ (x, y) | (y, row) <- zip [0 ..] rows, (x, c) <- zip [0 ..] row, c `elem` "O*" ]

-- | Parse the plaintext format. Comment lines start with @!@.
parsePlaintext :: String -> Either String Board
parsePlaintext txt
  | (bad : _) <- [ c | c <- concat rows, c `notElem` "O*." ] =
      Left ("unexpected character in plaintext pattern: " ++ show bad)
  | otherwise = Right (plainRows rows)
  where
    rows = map (filter (not . isSpace)) . filter (not . ("!" `isPrefixOf`)) $ lines txt

-- | Render a board as plaintext, cropped to its bounding box.
renderPlaintext :: Board -> String
renderPlaintext board = case boundingBox board of
  Nothing -> ""
  Just ((x0, y0), (x1, y1)) -> unlines
    [ [ if (x, y) `Set.member` board then 'O' else '.' | x <- [x0 .. x1] ]
    | y <- [y0 .. y1] ]

-- | Parse the RLE format, returning the rule from the header line (or
-- Conway's rule when the header has none) and the board.
parseRLE :: String -> Either String (Rule, Board)
parseRLE txt = case dropWhile ("#" `isPrefixOf`) (filter (not . all isSpace) (lines txt)) of
  [] -> Left "empty RLE file"
  (header : body) -> do
    rule <- headerRule header
    cells <- decode 0 0 (concat body)
    Right (rule, fromList cells)
  where
    -- The header is "x = 3, y = 3, rule = B3/S23"; only the rule matters to us
    -- because the board is unbounded.
    headerRule h
      | not ("x" `isPrefixOf` dropWhile isSpace h) = Left "RLE header must start with 'x ='"
      | otherwise =
          case [ trim (drop 1 (dropWhile (/= '=') f)) | f <- splitComma h
               , "rule" `isPrefixOf` trim f ] of
            (r : _) -> parseRule r
            []      -> Right conway

    -- Decode tokens: an optional run count, then b (dead), o (alive),
    -- $ (end of row) or ! (end of pattern).
    decode :: Int -> Int -> String -> Either String [Cell]
    decode _ _ [] = Right []
    decode x y s@(c : rest)
      | isSpace c = decode x y rest
      | isDigit c =
          let (ds, rest') = span isDigit s
          in token (read ds) x y rest'
      | otherwise = token 1 x y s

    token _ _ _ [] = Left "RLE run count at end of input"
    token n x y (c : rest) = case c of
      'b' -> decode (x + n) y rest
      'o' -> ([ (x + i, y) | i <- [0 .. n - 1] ] ++) <$> decode (x + n) y rest
      '$' -> decode 0 (y + n) rest
      '!' -> Right []
      _   -> Left ("unexpected character in RLE: " ++ show c)

    splitComma str = case break (== ',') str of
      (a, [])       -> [a]
      (a, _ : rest) -> a : splitComma rest
    trim = reverse . dropWhile isSpace . reverse . dropWhile isSpace

-- | Encode a board as RLE, cropped to its bounding box.
renderRLE :: Rule -> Board -> String
renderRLE rule board = case boundingBox board of
  Nothing -> "x = 0, y = 0, rule = " ++ showRule rule ++ "\n!\n"
  Just ((x0, y0), (x1, y1)) ->
    let row y = stripDead (runs [ (x, y) `Set.member` board | x <- [x0 .. x1] ])
        rowsTxt = [ row y | y <- [y0 .. y1] ]
        body = joinRows rowsTxt ++ "!"
    in "x = " ++ show (x1 - x0 + 1) ++ ", y = " ++ show (y1 - y0 + 1)
       ++ ", rule = " ++ showRule rule ++ "\n" ++ wrap 70 body ++ "\n"
  where
    runs = map (\g -> (length g, if head g then 'o' else 'b')) . group
    -- Trailing dead cells in a row are implied, so drop them.
    stripDead rs = reverse (dropWhile ((== 'b') . snd) (reverse rs))
    tok (1, c) = [c]
    tok (n, c) = show n ++ [c]
    -- Consecutive empty rows collapse into one "N$" token.
    joinRows [] = ""
    joinRows (r : rs) =
      let (empties, rest) = span null rs
          sep = case rest of
            [] -> ""
            _  -> tok (length empties + 1, '$')
      in concatMap tok r ++ sep ++ joinRows rest
    wrap n s
      | length s <= n = s
      | otherwise     = take n s ++ "\n" ++ wrap n (drop n s)

-- | Load a pattern file, choosing the format by extension (@.rle@ for RLE,
-- anything else is treated as plaintext).
parsePatternFile :: FilePath -> String -> Either String (Rule, Board)
parsePatternFile path contents
  | ".rle" `isSuffixOf` map toLower path = parseRLE contents
  | otherwise = (,) conway <$> parsePlaintext contents
