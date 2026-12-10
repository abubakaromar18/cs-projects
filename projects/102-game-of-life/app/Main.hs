-- | Command-line front end: animate, print, analyse or export a pattern.
module Main (main) where

import Control.Concurrent (threadDelay)
import Control.Monad (forM_, when)
import Data.Char (isDigit)
import System.Environment (getArgs)
import System.Exit (exitFailure)
import System.IO (hFlush, hPutStrLn, hSetBuffering, hSetEncoding, utf8, BufferMode (..), stderr, stdout)
import Text.Printf (printf)

import Life
import Patterns
import Render

data Mode = Animate | Final | Analyze | ExportRLE | ExportPlain | ListPatterns | Help
  deriving Eq

data Options = Options
  { optMode    :: Mode
  , optSource  :: String
  , optGens    :: Int
  , optDelayMs :: Int
  , optWidth   :: Int
  , optHeight  :: Int
  , optRule    :: Maybe Rule
  , optAscii   :: Bool
  }

defaults :: Options
defaults = Options Animate "glider" 200 80 60 30 Nothing False

usage :: String
usage = unlines
  [ "usage: life [PATTERN | FILE] [options]"
  , ""
  , "PATTERN is a built-in name (see --list); FILE is a .cells or .rle file."
  , ""
  , "  -n, --gens N      generations to run (default 200)"
  , "  -d, --delay MS    milliseconds between frames (default 80)"
  , "  -w, --width N     viewport width in cells (default 60)"
  , "  -H, --height N    viewport height in cells (default 30)"
  , "  -r, --rule B/S    override the rule, e.g. B36/S23"
  , "      --ascii       draw with # and . instead of block characters"
  , "      --final       print only the generation after N steps"
  , "      --analyze     report period / spaceship speed / extinction"
  , "      --rle         print the pattern after N steps as RLE"
  , "      --cells       print the pattern after N steps as plaintext"
  , "  -l, --list        list built-in patterns"
  , "  -h, --help        show this help"
  ]

parseArgs :: [String] -> Either String Options
parseArgs = go defaults
  where
    go o [] = Right o
    go o (flag : rest) = case flag of
      "--list"    -> go o { optMode = ListPatterns } rest
      "-l"        -> go o { optMode = ListPatterns } rest
      "--help"    -> go o { optMode = Help } rest
      "-h"        -> go o { optMode = Help } rest
      "--ascii"   -> go o { optAscii = True } rest
      "--final"   -> go o { optMode = Final } rest
      "--analyze" -> go o { optMode = Analyze } rest
      "--rle"     -> go o { optMode = ExportRLE } rest
      "--cells"   -> go o { optMode = ExportPlain } rest
      _ | flag `elem` ["-n", "--gens"]   -> int rest $ \v r -> go o { optGens = v } r
        | flag `elem` ["-d", "--delay"]  -> int rest $ \v r -> go o { optDelayMs = v } r
        | flag `elem` ["-w", "--width"]  -> int rest $ \v r -> go o { optWidth = max 1 v } r
        | flag `elem` ["-H", "--height"] -> int rest $ \v r -> go o { optHeight = max 1 v } r
        | flag `elem` ["-r", "--rule"]   -> case rest of
            (v : r) -> parseRule v >>= \rule -> go o { optRule = Just rule } r
            []      -> Left (flag ++ " needs a value")
        | take 1 flag == "-" -> Left ("unknown option " ++ flag)
        | otherwise          -> go o { optSource = flag } rest
      where
        int (v : r) k | not (null v), all isDigit v = k (read v) r
        int _ _ = Left (flag ++ " needs a non-negative number")

-- | Resolve the source to a rule and board: a built-in name first, else a file.
loadSource :: String -> IO (Either String (Rule, Board))
loadSource src = case lookupPattern src of
  Just p  -> pure (Right (patRule p, patBoard p))
  Nothing -> do
    contents <- readFile src
    pure (parsePatternFile src contents)

main :: IO ()
main = do
  hSetEncoding stdout utf8
  args <- getArgs
  opts <- either die' pure (parseArgs args)
  case optMode opts of
    Help -> putStr usage
    ListPatterns ->
      forM_ library $ \p -> printf "  %-15s %s\n" (patName p) (patDescription p)
    _ -> do
      loaded <- loadSource (optSource opts)
      (fileRule, board0) <- either die' pure loaded
      let rule = maybe fileRule id (optRule opts)
          gens = take (optGens opts + 1) (generations rule board0)
          final = last gens
      case optMode opts of
        Animate     -> animate opts rule gens
        Final       -> do
          putStrLn (statusLine rule (optGens opts) final)
          putStr (renderViewport (optAscii opts) (fitViewport (optWidth opts) (optHeight opts) final) final)
        ExportRLE   -> putStr (renderRLE rule final)
        ExportPlain -> putStr (renderPlaintext final)
        Analyze     -> analyze rule (optGens opts) board0
  where
    die' msg = hPutStrLn stderr ("life: " ++ msg) >> exitFailure

animate :: Options -> Rule -> [Board] -> IO ()
animate opts rule gens = do
  hSetBuffering stdout (BlockBuffering Nothing)
  putStr "\ESC[?25l"   -- hide the cursor while animating
  let start = fitViewport (optWidth opts) (optHeight opts) (head gens)
      frames = zip [0 :: Int ..] gens
      loop _ [] = pure ()
      loop vp ((g, b) : rest) = do
        let vp' = followViewport b vp
        putStr "\ESC[H\ESC[2J"
        putStrLn (statusLine rule g b)
        putStr (renderViewport (optAscii opts) vp' b)
        hFlush stdout
        when (population b > 0 || g == 0) $ threadDelay (optDelayMs opts * 1000)
        if population b == 0 && g > 0 then putStrLn "(extinct)" else loop vp' rest
  loop start frames
  putStr "\ESC[?25h"
  hFlush stdout

analyze :: Rule -> Int -> Board -> IO ()
analyze rule limit board = do
  printf "rule %s, %d cells, searching %d generations\n" (showRule rule) (population board) limit
  case detectPeriod rule limit board of
    Nothing -> putStrLn "no repetition found (try a larger -n)"
    Just (Extinct g) -> printf "dies out at generation %d\n" g
    Just (Cycle start p (dx, dy))
      | p == 1 && (dx, dy) == (0, 0) -> describe start "still life"
      | (dx, dy) == (0, 0)           -> describe start ("oscillator with period " ++ show p)
      | otherwise -> describe start
          ("spaceship with period " ++ show p ++ ", moving " ++ show (dx, dy)
           ++ " per period (speed " ++ speed dx dy p ++ ")")
  where
    describe start what
      | start == 0 = putStrLn what
      | otherwise  = printf "settles at generation %d into a %s\n" start what
    speed dx dy p =
      let d = max (abs dx) (abs dy)
          g = gcd d p
      in (if d `div` g == 1 then "" else show (d `div` g)) ++ "c/" ++ show (p `div` g)
