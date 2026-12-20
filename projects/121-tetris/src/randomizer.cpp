#include "tetris/randomizer.hpp"

#include <algorithm>
#include <array>

namespace tetris {

BagRandomizer::BagRandomizer(std::uint32_t seed) : rng_(seed) {}

void BagRandomizer::refill() {
    std::array<PieceType, kPieceTypeCount> bag = kAllPieceTypes;
    // Fisher-Yates via std::shuffle; uniform over all 7! orderings.
    std::shuffle(bag.begin(), bag.end(), rng_);
    queue_.insert(queue_.end(), bag.begin(), bag.end());
}

PieceType BagRandomizer::peek(std::size_t index) {
    while (queue_.size() <= index) refill();
    return queue_[index];
}

PieceType BagRandomizer::next() {
    const PieceType piece = peek(0);
    queue_.pop_front();
    return piece;
}

}  // namespace tetris
