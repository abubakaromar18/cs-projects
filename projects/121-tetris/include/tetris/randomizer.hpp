// "7-bag" piece randomizer: each bag holds one of each of the seven pieces in
// a shuffled order. This bounds droughts (at most 12 pieces between two I
// pieces) while still feeling random. Seeded, so games are reproducible.
#pragma once

#include <cstddef>
#include <cstdint>
#include <deque>
#include <random>

#include "tetris/piece.hpp"

namespace tetris {

class BagRandomizer {
public:
    explicit BagRandomizer(std::uint32_t seed);

    // Remove and return the next piece.
    PieceType next();

    // Look `index` pieces ahead without consuming (0 = the next piece).
    PieceType peek(std::size_t index);

private:
    void refill();  // append one freshly shuffled bag

    std::mt19937 rng_;
    std::deque<PieceType> queue_;
};

}  // namespace tetris
