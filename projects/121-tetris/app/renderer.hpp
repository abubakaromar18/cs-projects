// SFML drawing for the game: playfield, ghost piece, hold box, next queue,
// HUD and overlays. Only reads from tetris::Game; never changes it.
#pragma once

#include <SFML/Graphics.hpp>
#include <string>

#include "tetris/game.hpp"

namespace app {

class Renderer {
public:
    static constexpr int kCell = 30;     // pixels per board cell
    static constexpr int kMargin = 20;
    static constexpr int kSideWidth = 160;

    static unsigned windowWidth() { return kSideWidth * 2 + tetris::Board::kWidth * kCell + kMargin * 2; }
    static unsigned windowHeight() { return tetris::Board::kVisibleHeight * kCell + kMargin * 2; }

    explicit Renderer(sf::RenderTarget& target) : target_(target) {}

    // `flashText`/`flashAlpha` show the latest clear name ("TETRIS") fading out.
    void draw(tetris::Game& game, const std::string& flashText, float flashAlpha, int highScore);

private:
    void drawCell(float px, float py, float size, sf::Color fill, bool outlineOnly = false);
    void drawBoard(const tetris::Game& game);
    void drawMiniPiece(tetris::PieceType type, float cx, float cy, float cell, bool dim);
    void drawText(const std::string& text, float x, float y, float pixel, sf::Color color);
    void drawCenteredText(const std::string& text, float cx, float y, float pixel, sf::Color color);

    sf::RenderTarget& target_;
};

sf::Color pieceColor(tetris::PieceType type);

}  // namespace app
