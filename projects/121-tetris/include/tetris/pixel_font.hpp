// A tiny built-in 3x5 bitmap font, so the game needs no font files on disk.
// Each glyph is five rows of three characters, '1' = lit pixel.
#pragma once

#include <array>
#include <string_view>

namespace tetris {

inline constexpr int kGlyphWidth = 3;
inline constexpr int kGlyphHeight = 5;

using Glyph = std::array<std::string_view, kGlyphHeight>;

// Glyph for `c` (case-insensitive). Unknown characters render as blank.
const Glyph& glyphFor(char c);

// True if `c` has a real glyph (space counts).
bool hasGlyph(char c);

}  // namespace tetris
