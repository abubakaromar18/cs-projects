-- | Unit tests (HUnit) and property tests (QuickCheck) for the Life library.
module Main (main) where

import qualified Data.Set as Set
import System.Exit (exitFailure, exitSuccess)
import Test.HUnit
import Test.QuickCheck

import Life
import Patterns
import Render

pat :: String -> Board
pat name = maybe (error ("missing pattern " ++ name)) patBoard (lookupPattern name)

nth :: Int -> Board -> Board
nth n b = generations conway b !! n

unitTests :: Test
unitTests = TestList
  [ "empty board stays empty" ~: step Set.empty ~?= Set.empty
  , "single cell dies" ~: step (fromList [(0, 0)]) ~?= Set.empty
  , "block is a still life" ~: step (pat "block") ~?= pat "block"
  , "blinker flips to vertical" ~:
      step (pat "blinker") ~?= fromList [(1, -1), (1, 0), (1, 1)]
  , "blinker has period 2" ~: nth 2 (pat "blinker") ~?= pat "blinker"
  , "toad has period 2" ~: nth 2 (pat "toad") ~?= pat "toad"
  , "pulsar has period 3" ~: nth 3 (pat "pulsar") ~?= pat "pulsar"
  , "pentadecathlon has period 15" ~:
      detectPeriod conway 50 (pat "pentadecathlon") ~?= Just (Cycle 0 15 (0, 0))
  , "glider moves (1,1) every 4 generations" ~:
      nth 4 (pat "glider") ~?= translate (1, 1) (pat "glider")
  , "glider detected as c/4 spaceship" ~:
      detectPeriod conway 10 (pat "glider") ~?= Just (Cycle 0 4 (1, 1))
  , "lwss moves 2 cells left every 4 generations" ~:
      detectPeriod conway 10 (pat "lwss") ~?= Just (Cycle 0 4 (-2, 0))
  , "diehard dies at generation 130" ~:
      detectPeriod conway 200 (pat "diehard") ~?= Just (Extinct 130)
  , "gosper gun has 36 cells and grows by a glider per 30 gens" ~: do
      population (pat "gosper-gun") @?= 36
      population (nth 30 (pat "gosper-gun")) @?= 36 + 5
  , "r-pentomino reaches 116 cells at generation 1103" ~:
      population (nth 1103 (pat "r-pentomino")) ~?= 116
  , "replicator copies itself under HighLife" ~:
      -- After 12 generations the B36/S23 replicator holds two copies of itself.
      population (generations highLife (pat "replicator") !! 12) ~?= 2 * population (pat "replicator")
  , "neighbours are the 8 surrounding cells" ~:
      Set.fromList (neighbours (0, 0)) ~?=
        Set.fromList [ (x, y) | x <- [-1, 0, 1], y <- [-1, 0, 1], (x, y) /= (0, 0) ]
  , "boundingBox of empty board" ~: boundingBox Set.empty ~?= Nothing
  , "boundingBox of glider" ~: boundingBox (pat "glider") ~?= Just ((0, 0), (2, 2))
  , "parseRule B3/S23" ~: parseRule "B3/S23" ~?= Right conway
  , "parseRule S23/B36 (reversed, lower case)" ~: parseRule "s23/b36" ~?= Right highLife
  , "parseRule rejects junk" ~: assertBool "should fail" (isLeft (parseRule "hello"))
  , "parseRule rejects 9 neighbours" ~: assertBool "should fail" (isLeft (parseRule "B9/S2"))
  , "showRule" ~: showRule highLife ~?= "B36/S23"
  , "plaintext parse with comments" ~:
      parsePlaintext "!Name: glider\n.O.\n..O\nOOO\n" ~?= Right (pat "glider")
  , "plaintext rejects junk" ~: assertBool "should fail" (isLeft (parsePlaintext "OXO"))
  , "plaintext render" ~: renderPlaintext (pat "glider") ~?= ".O.\n..O\nOOO\n"
  , "RLE parse glider" ~:
      parseRLE "#N Glider\nx = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n" ~?= Right (conway, pat "glider")
  , "RLE header without rule defaults to Conway" ~:
      fmap fst (parseRLE "x = 3, y = 1\n3o!") ~?= Right conway
  , "RLE with multi-row skip and line breaks" ~:
      fmap snd (parseRLE "x = 1, y = 3\no2$\no!") ~?= Right (fromList [(0, 0), (0, 2)])
  , "RLE render glider" ~:
      renderRLE conway (pat "glider") ~?= "x = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n"
  , "RLE rejects bad characters" ~: assertBool "should fail" (isLeft (parseRLE "x = 1, y = 1\nq!"))
  , "file loader picks format by extension" ~:
      parsePatternFile "g.RLE" "x = 3, y = 1\n3o!" ~?= Right (conway, pat "blinker")
  , "ascii viewport render" ~:
      renderViewport True (Viewport 0 0 3 3) (pat "glider") ~?= ".#.\n..#\n###\n"
  , "half-block viewport packs two rows per line" ~:
      renderViewport False (Viewport 0 0 3 2) (fromList [(0, 0), (1, 1), (2, 0), (2, 1)])
        ~?= "▀▄█\n"
  , "follow viewport stays put while pattern fits" ~:
      followViewport (pat "blinker") (Viewport (-5) (-5) 20 20) ~?= Viewport (-5) (-5) 20 20
  , "follow viewport recentres when pattern leaves" ~:
      followViewport (fromList [(100, 100)]) (Viewport 0 0 10 10) ~?= Viewport 95 95 10 10
  ]
  where
    isLeft = either (const True) (const False)

-- | Random small boards near the origin.
newtype SmallBoard = SmallBoard Board deriving Show

instance Arbitrary SmallBoard where
  arbitrary = do
    cells <- listOf ((,) <$> choose (-6, 6) <*> choose (-6, 6))
    pure (SmallBoard (fromList cells))
  shrink (SmallBoard b) = [ SmallBoard (Set.delete c b) | c <- Set.toList b ]

-- | A direct, obviously-correct reference: count neighbours of every cell in
-- a window big enough to contain all possible births.
referenceStep :: Board -> Board
referenceStep b = case boundingBox b of
  Nothing -> b
  Just ((x0, y0), (x1, y1)) -> fromList
    [ c | x <- [x0 - 1 .. x1 + 1], y <- [y0 - 1 .. y1 + 1], let c = (x, y)
        , let n = length (filter (`Set.member` b) (neighbours c))
        , n == 3 || (n == 2 && c `Set.member` b) ]

prop_matchesReference :: SmallBoard -> Bool
prop_matchesReference (SmallBoard b) = step b == referenceStep b

prop_translationInvariant :: SmallBoard -> (Int, Int) -> Bool
prop_translationInvariant (SmallBoard b) d = step (translate d b) == translate d (step b)

-- | Life's rule is symmetric, so mirroring commutes with stepping.
prop_mirrorInvariant :: SmallBoard -> Bool
prop_mirrorInvariant (SmallBoard b) = step (mirror b) == mirror (step b)
  where mirror = Set.map (\(x, y) -> (negate x, y))

-- | Births need live neighbours, so the pattern grows by at most one cell
-- in each direction per generation (the "speed of light" c).
prop_speedOfLight :: SmallBoard -> Bool
prop_speedOfLight (SmallBoard b) = case (boundingBox b, boundingBox (step b)) of
  (Just ((a, c), (d, e)), Just ((a', c'), (d', e'))) ->
    a' >= a - 1 && c' >= c - 1 && d' <= d + 1 && e' <= e + 1
  _ -> True

prop_plaintextRoundTrip :: SmallBoard -> Bool
prop_plaintextRoundTrip (SmallBoard b) =
  parsePlaintext (renderPlaintext b) == Right (normalize b)

prop_rleRoundTrip :: SmallBoard -> Bool
prop_rleRoundTrip (SmallBoard b) =
  parseRLE (renderRLE highLife b) == Right (highLife, normalize b)

prop_ruleRoundTrip :: SmallBoard -> Bool
prop_ruleRoundTrip _ = all (\r -> parseRule (showRule r) == Right r) [conway, highLife]

main :: IO ()
main = do
  counts <- runTestTT unitTests
  let props =
        [ ("step matches brute-force reference", property prop_matchesReference)
        , ("step commutes with translation", property prop_translationInvariant)
        , ("step commutes with mirroring", property prop_mirrorInvariant)
        , ("growth limited by speed of light", property prop_speedOfLight)
        , ("plaintext round trip", property prop_plaintextRoundTrip)
        , ("RLE round trip", property prop_rleRoundTrip)
        , ("rule round trip", property prop_ruleRoundTrip)
        ]
  results <- mapM (\(name, p) -> putStrLn ("prop: " ++ name) >> quickCheckResult (withMaxSuccess 300 p)) props
  if errors counts + failures counts == 0 && all isSuccess results
    then putStrLn "All tests passed." >> exitSuccess
    else exitFailure
