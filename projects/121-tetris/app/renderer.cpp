#include "renderer.hpp"

#include <algorithm>

#include "tetris/pixel_font.hpp"

namespace app {
namespace {

const sf::Color kBackground(18, 18, 28);
const sf::Color kWell(28, 28, 42);
const sf::Color kGrid(40, 40, 58);
const sf::Color kText(230, 230, 240);
const sf::Color kDimText(140, 140, 160);

constexpr float kBoardX = Renderer::kMargin + Renderer::kSideWidth;
constexpr float kBoardY = Renderer::kMargin;

sf::Color withAlpha(sf::Color c, sf::Uint8 a) { c.a = a; return c; }

}  // namespace

// Standard guideline colors.
sf::Color pieceColor(tetris::PieceType type) {
    using tetris::PieceType;
    switch (type) {
        case PieceType::I: return {0, 220, 230};
        case PieceType::O: return {240, 210, 0};
        case PieceType::T: return {170, 60, 220};
        case PieceType::S: return {60, 210, 70};
        case PieceType::Z: return {230, 50, 60};
        case PieceType::J: return {40, 90, 230};
        case PieceType::L: return {245, 140, 20};
    }
    return sf::Color::White;
}

void Renderer::drawCell(float px, float py, float size, sf::Color fill, bool outlineOnly) {
    sf::RectangleShape rect({size - 2.f, size - 2.f});
    rect.setPosition(px + 1.f, py + 1.f);
    if (outlineOnly) {
        rect.setFillColor(withAlpha(fill, 40));
        rect.setOutlineColor(withAlpha(fill, 170));
        rect.setOutlineThickness(-2.f);
    } else {
        rect.setFillColor(fill);
        // A lighter top edge gives a simple bevel.
        sf::RectangleShape shine({size - 2.f, 3.f});
        shine.setPosition(px + 1.f, py + 1.f);
        shine.setFillColor(sf::Color(255, 255, 255, 70));
        target_.draw(rect);
        target_.draw(shine);
        return;
    }
    target_.draw(rect);
}

void Renderer::drawText(const std::string& text, float x, float y, float pixel, sf::Color color) {
    sf::RectangleShape dot({pixel, pixel});
    dot.setFillColor(color);
    float cursor = x;
    for (char c : text) {
        const tetris::Glyph& g = tetris::glyphFor(c);
        for (int row = 0; row < tetris::kGlyphHeight; ++row) {
            for (int col = 0; col < tetris::kGlyphWidth; ++col) {
                if (g[row][col] == '1') {
                    dot.setPosition(cursor + col * pixel, y + row * pixel);
                    target_.draw(dot);
                }
            }
        }
        cursor += (tetris::kGlyphWidth + 1) * pixel;
    }
}

void Renderer::drawCenteredText(const std::string& text, float cx, float y, float pixel, sf::Color color) {
    const float width = text.size() * (tetris::kGlyphWidth + 1) * pixel - pixel;
    drawText(text, cx - width / 2.f, y, pixel, color);
}

// Draw a piece's spawn shape centered on (cx, cy) — for hold and next boxes.
void Renderer::drawMiniPiece(tetris::PieceType type, float cx, float cy, float cell, bool dim) {
    const auto& cells = tetris::shapeCells(type, tetris::Rotation::Spawn);
    int minX = 9, maxX = -9, minY = 9, maxY = -9;
    for (const auto& c : cells) {
        minX = std::min(minX, c.x); maxX = std::max(maxX, c.x);
        minY = std::min(minY, c.y); maxY = std::max(maxY, c.y);
    }
    const float w = (maxX - minX + 1) * cell;
    const float h = (maxY - minY + 1) * cell;
    sf::Color color = pieceColor(type);
    if (dim) color = sf::Color(90, 90, 100);
    for (const auto& c : cells) {
        drawCell(cx - w / 2.f + (c.x - minX) * cell, cy - h / 2.f + (c.y - minY) * cell, cell, color);
    }
}

void Renderer::drawBoard(const tetris::Game& game) {
    using tetris::Board;
    sf::RectangleShape well({float(Board::kWidth * kCell), float(Board::kVisibleHeight * kCell)});
    well.setPosition(kBoardX, kBoardY);
    well.setFillColor(kWell);
    well.setOutlineColor(kGrid);
    well.setOutlineThickness(3.f);
    target_.draw(well);

    // Faint grid lines.
    sf::RectangleShape line;
    line.setFillColor(kGrid);
    for (int x = 1; x < Board::kWidth; ++x) {
        line.setSize({1.f, float(Board::kVisibleHeight * kCell)});
        line.setPosition(kBoardX + x * kCell, kBoardY);
        target_.draw(line);
    }
    for (int y = 1; y < Board::kVisibleHeight; ++y) {
        line.setSize({float(Board::kWidth * kCell), 1.f});
        line.setPosition(kBoardX, kBoardY + y * kCell);
        target_.draw(line);
    }

    auto toScreenY = [](int boardY) { return kBoardY + (boardY - Board::kHiddenRows) * kCell; };

    // Locked blocks.
    for (int y = Board::kHiddenRows; y < Board::kHeight; ++y) {
        for (int x = 0; x < Board::kWidth; ++x) {
            if (auto t = game.board().at(x, y)) drawCell(kBoardX + x * kCell, toScreenY(y), kCell, pieceColor(*t));
        }
    }

    if (game.state() == tetris::GameState::GameOver) return;

    // Ghost first, then the active piece on top of it.
    const sf::Color color = pieceColor(game.active().type);
    for (const auto& c : game.ghost().cells()) {
        if (c.y >= Board::kHiddenRows) drawCell(kBoardX + c.x * kCell, toScreenY(c.y), kCell, color, true);
    }
    for (const auto& c : game.active().cells()) {
        if (c.y >= Board::kHiddenRows) drawCell(kBoardX + c.x * kCell, toScreenY(c.y), kCell, color);
    }
}

void Renderer::draw(tetris::Game& game, const std::string& flashText, float flashAlpha, int highScore) {
    target_.clear(kBackground);
    drawBoard(game);

    // Left column: hold and stats.
    const float leftCx = kMargin + kSideWidth / 2.f;
    drawCenteredText("HOLD", leftCx, kBoardY, 4.f, kDimText);
    if (auto held = game.held()) drawMiniPiece(*held, leftCx, kBoardY + 70.f, 24.f, !game.holdAvailable());

    float y = kBoardY + 150.f;
    auto stat = [&](const std::string& label, const std::string& value) {
        drawCenteredText(label, leftCx, y, 3.f, kDimText);
        drawCenteredText(value, leftCx, y + 22.f, 5.f, kText);
        y += 70.f;
    };
    stat("SCORE", std::to_string(game.score()));
    stat("LEVEL", std::to_string(game.level()));
    stat("LINES", std::to_string(game.lines()));
    stat("BEST", std::to_string(std::max(highScore, game.score())));

    // Right column: next queue (first piece larger).
    const float rightCx = kBoardX + tetris::Board::kWidth * kCell + kSideWidth / 2.f;
    drawCenteredText("NEXT", rightCx, kBoardY, 4.f, kDimText);
    const auto next = game.preview();
    float ny = kBoardY + 70.f;
    for (std::size_t i = 0; i < next.size(); ++i) {
        drawMiniPiece(next[i], rightCx, ny, i == 0 ? 24.f : 18.f, false);
        ny += i == 0 ? 90.f : 70.f;
    }

    const float boardCx = kBoardX + tetris::Board::kWidth * kCell / 2.f;

    // Clear-name flash ("T-SPIN DOUBLE", "B2B TETRIS").
    if (flashAlpha > 0.f && !flashText.empty()) {
        const auto a = static_cast<sf::Uint8>(std::clamp(flashAlpha, 0.f, 1.f) * 255.f);
        drawCenteredText(flashText, boardCx, kBoardY + 120.f, flashText.size() > 18 ? 3.f : 4.f, withAlpha(sf::Color(255, 230, 120), a));
    }

    // Overlays.
    auto overlay = [&](const std::string& title, const std::string& hint) {
        sf::RectangleShape shade({float(tetris::Board::kWidth * kCell), float(tetris::Board::kVisibleHeight * kCell)});
        shade.setPosition(kBoardX, kBoardY);
        shade.setFillColor(sf::Color(0, 0, 0, 170));
        target_.draw(shade);
        drawCenteredText(title, boardCx, kBoardY + 250.f, 7.f, kText);
        drawCenteredText(hint, boardCx, kBoardY + 310.f, 3.f, kDimText);
    };
    if (game.state() == tetris::GameState::Paused) overlay("PAUSED", "P TO RESUME");
    if (game.state() == tetris::GameState::GameOver) overlay("GAME OVER", "R TO RESTART");
}

}  // namespace app
