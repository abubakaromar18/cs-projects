-- | Drawing a window onto the infinite board as text.
module Render
  ( Viewport (..)
  , fitViewport
  , followViewport
  , renderViewport
  , statusLine
  ) where

import qualified Data.Set as Set

import Life

-- | A rectangular window: top-left corner plus width and height in cells.
data Viewport = Viewport
  { vpX :: Int
  , vpY :: Int
  , vpW :: Int
  , vpH :: Int
  } deriving (Eq, Show)

-- | A viewport of the given size centred on the pattern's bounding box.
fitViewport :: Int -> Int -> Board -> Viewport
fitViewport w h board = case boundingBox board of
  Nothing -> Viewport (negate (w `div` 2)) (negate (h `div` 2)) w h
  Just ((x0, y0), (x1, y1)) ->
    Viewport ((x0 + x1) `div` 2 - w `div` 2) ((y0 + y1) `div` 2 - h `div` 2) w h

-- | Keep the camera still while the pattern fits, and recentre only when some
-- live cell leaves the window. This avoids a jittery view for oscillators
-- while still following spaceships across the plane.
followViewport :: Board -> Viewport -> Viewport
followViewport board vp@(Viewport x y w h) = case boundingBox board of
  Nothing -> vp
  Just ((x0, y0), (x1, y1))
    | x0 >= x && x1 < x + w && y0 >= y && y1 < y + h -> vp
    | otherwise -> fitViewport w h board

-- | Draw the window. Each output character covers one cell horizontally and
-- two cells vertically using half-block glyphs, so cells look roughly square
-- in a terminal. With @ascii = True@ it uses one row per cell and @#@ / @.@.
renderViewport :: Bool -> Viewport -> Board -> String
renderViewport ascii (Viewport x0 y0 w h) board
  | ascii = unlines
      [ [ if alive (x, y) then '#' else '.' | x <- [x0 .. x0 + w - 1] ]
      | y <- [y0 .. y0 + h - 1] ]
  | otherwise = unlines
      [ [ glyph (alive (x, y)) (alive (x, y + 1)) | x <- [x0 .. x0 + w - 1] ]
      | y <- [y0, y0 + 2 .. y0 + h - 1] ]
  where
    alive c = c `Set.member` board
    glyph True  True  = '█'
    glyph True  False = '▀'
    glyph False True  = '▄'
    glyph False False = ' '

statusLine :: Rule -> Int -> Board -> String
statusLine rule gen board =
  "gen " ++ show gen ++ "  pop " ++ show (population board)
    ++ "  rule " ++ showRule rule
    ++ maybe "" (\(lo, hi) -> "  box " ++ show lo ++ ".." ++ show hi) (boundingBox board)
