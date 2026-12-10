-- | Core of Conway's Game of Life on an unbounded grid.
--
-- The board is stored sparsely as the set of live cells, so it has no edges:
-- a glider can fly forever and memory only grows with the population, not
-- with the area the pattern has covered.
module Life
  ( Cell
  , Board
  , Rule (..)
  , conway
  , highLife
  , parseRule
  , showRule
  , fromList
  , toList
  , population
  , neighbours
  , step
  , stepWith
  , generations
  , boundingBox
  , translate
  , normalize
  , Period (..)
  , detectPeriod
  ) where

import qualified Data.Map.Strict as Map
import qualified Data.Set as Set
import Data.Char (isDigit)
import Data.List (sort)

-- | A cell coordinate as @(x, y)@. @x@ grows to the right, @y@ grows downward.
type Cell = (Int, Int)

-- | The set of live cells. Every cell not in the set is dead.
type Board = Set.Set Cell

-- | A "life-like" rule in B/S notation: a dead cell is born when its live
-- neighbour count is in 'birth'; a live cell survives when it is in 'survive'.
data Rule = Rule
  { birth   :: Set.Set Int
  , survive :: Set.Set Int
  } deriving (Eq, Show)

-- | Conway's original rule, B3/S23.
conway :: Rule
conway = Rule (Set.fromList [3]) (Set.fromList [2, 3])

-- | HighLife, B36/S23, which has a small self-replicating pattern.
highLife :: Rule
highLife = Rule (Set.fromList [3, 6]) (Set.fromList [2, 3])

-- | Parse a rule string such as @"B3/S23"@ (case-insensitive, either order).
parseRule :: String -> Either String Rule
parseRule s = case splitOn '/' s of
  [a, b] -> do
    (k1, d1) <- part a
    (k2, d2) <- part b
    case (k1, k2) of
      ('B', 'S') -> Right (Rule d1 d2)
      ('S', 'B') -> Right (Rule d2 d1)
      _          -> Left ("rule needs one B part and one S part: " ++ s)
  _ -> Left ("rule must look like B3/S23: " ++ s)
  where
    part (c : ds)
      | c `elem` "Bb", all isNeighbourDigit ds = Right ('B', digits ds)
      | c `elem` "Ss", all isNeighbourDigit ds = Right ('S', digits ds)
    part p = Left ("bad rule part: " ++ show p)
    isNeighbourDigit d = isDigit d && d /= '9'
    digits = Set.fromList . map (\d -> fromEnum d - fromEnum '0')

-- | Render a rule back into B/S notation.
showRule :: Rule -> String
showRule (Rule b s) = "B" ++ concatMap show (Set.toAscList b)
                   ++ "/S" ++ concatMap show (Set.toAscList s)

splitOn :: Char -> String -> [String]
splitOn sep str = case break (== sep) str of
  (chunk, [])       -> [chunk]
  (chunk, _ : rest) -> chunk : splitOn sep rest

fromList :: [Cell] -> Board
fromList = Set.fromList

-- | Live cells in row-major order (top to bottom, then left to right).
toList :: Board -> [Cell]
toList = map (\(y, x) -> (x, y)) . sort . map (\(x, y) -> (y, x)) . Set.toList

population :: Board -> Int
population = Set.size

-- | The eight cells surrounding a cell (the Moore neighbourhood).
neighbours :: Cell -> [Cell]
neighbours (x, y) =
  [ (x + dx, y + dy) | dx <- [-1, 0, 1], dy <- [-1, 0, 1], (dx, dy) /= (0, 0) ]

-- | Advance one generation under Conway's rule.
step :: Board -> Board
step = stepWith conway

-- | Advance one generation under any life-like rule.
--
-- Only live cells and their neighbours can change state, so instead of
-- scanning a grid we let every live cell "vote" for each of its neighbours.
-- The resulting map holds the neighbour count of every cell that has at least
-- one live neighbour; cells absent from it have zero. This makes a step
-- O(n log n) in the population, independent of how spread out it is.
--
-- (B0 rules, where empty space is born, would need special handling for the
-- infinite dead background; 'parseRule' accepts them but cells with zero
-- neighbours are never considered, so such rules behave as if B0 were absent.)
stepWith :: Rule -> Board -> Board
stepWith rule board = Map.keysSet (Map.filterWithKey alive counts)
  where
    counts :: Map.Map Cell Int
    counts = Map.fromListWith (+)
      [ (n, 1) | c <- Set.toList board, n <- neighbours c ]

    alive cell k
      | cell `Set.member` board = k `Set.member` survive rule
      | otherwise               = k `Set.member` birth rule

-- | The infinite, lazy list of generations starting with the given board.
generations :: Rule -> Board -> [Board]
generations rule = iterate (stepWith rule)

-- | Smallest rectangle containing every live cell, as
-- @((minX, minY), (maxX, maxY))@, or 'Nothing' for an empty board.
boundingBox :: Board -> Maybe (Cell, Cell)
boundingBox board
  | Set.null board = Nothing
  | otherwise = Just ((minimum xs, minimum ys), (maximum xs, maximum ys))
  where
    xs = map fst (Set.toList board)
    ys = map snd (Set.toList board)

translate :: (Int, Int) -> Board -> Board
translate (dx, dy) = Set.map (\(x, y) -> (x + dx, y + dy))

-- | Shift a pattern so its bounding box starts at (0, 0). Two boards that are
-- translations of each other normalize to the same board.
normalize :: Board -> Board
normalize board = case boundingBox board of
  Nothing                 -> board
  Just ((x0, y0), _)      -> translate (negate x0, negate y0) board

-- | How a pattern repeats, as found by 'detectPeriod'.
data Period
  = Extinct Int                 -- ^ All cells died at this generation.
  | Cycle Int Int (Int, Int)    -- ^ @Cycle start period shift@: from generation
                                --   @start@ the pattern repeats every @period@
                                --   generations, moved by @shift@ each time
                                --   (a shift of (0,0) is an oscillator or
                                --   still life; anything else is a spaceship).
  deriving (Eq, Show)

-- | Run up to @limit@ generations looking for a repeat of an earlier shape.
-- Each generation is keyed by its normalized shape, so spaceships are caught
-- as well as oscillators. Returns 'Nothing' if nothing repeats in time.
detectPeriod :: Rule -> Int -> Board -> Maybe Period
detectPeriod rule limit = go Map.empty 0
  where
    go seen gen board
      | Set.null board = Just (Extinct gen)
      | gen > limit    = Nothing
      | otherwise =
          let shape  = normalize board
              origin = maybe (0, 0) fst (boundingBox board)
          in case Map.lookup shape seen of
               Just (g0, (x0, y0)) ->
                 Just (Cycle g0 (gen - g0) (fst origin - x0, snd origin - y0))
               Nothing ->
                 go (Map.insert shape (gen, origin) seen) (gen + 1) (stepWith rule board)
