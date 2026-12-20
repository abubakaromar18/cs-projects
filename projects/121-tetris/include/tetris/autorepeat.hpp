// Delayed Auto Shift (DAS) / Auto Repeat Rate (ARR): the key-repeat model
// competitive Tetris uses for held movement keys. Pressing a key moves once;
// holding it waits `das` seconds, then repeats every `arr` seconds.
//
// Kept separate from SFML so the timing logic can be unit tested.
#pragma once

namespace tetris {

class AutoRepeat {
public:
    AutoRepeat(double dasSeconds, double arrSeconds) : das_(dasSeconds), arr_(arrSeconds) {}

    // Feed the key's current state and the frame time. Returns how many moves
    // to perform this frame. With arr == 0 a charged key returns kInstant
    // (enough to cross the whole board).
    int update(bool held, double seconds);

    void reset() { wasHeld_ = false; timer_ = 0.0; charged_ = false; }

    static constexpr int kInstant = 10;

private:
    double das_;
    double arr_;
    bool wasHeld_ = false;
    bool charged_ = false;  // DAS has elapsed
    double timer_ = 0.0;
};

inline int AutoRepeat::update(bool held, double seconds) {
    if (!held) {
        reset();
        return 0;
    }
    if (!wasHeld_) {  // fresh press: move once immediately
        wasHeld_ = true;
        timer_ = 0.0;
        charged_ = false;
        return 1;
    }
    timer_ += seconds;
    if (!charged_) {
        if (timer_ < das_) return 0;
        charged_ = true;
        timer_ -= das_;
        if (arr_ <= 0.0) return kInstant;
        // The first repeat fires the moment DAS charges.
        int moves = 1;
        while (timer_ >= arr_) { timer_ -= arr_; ++moves; }
        return moves;
    }
    if (arr_ <= 0.0) return kInstant;
    int moves = 0;
    while (timer_ >= arr_) { timer_ -= arr_; ++moves; }
    return moves;
}

}  // namespace tetris
