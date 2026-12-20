// SFML frontend: window, fixed-timestep loop, keyboard input with DAS/ARR,
// and the clear-name flash. All game rules live in the tetris library.
//
// Usage: tetris [--level N] [--seed N] [--screenshot FILE]
//   --screenshot renders a short scripted game to FILE (PNG) and exits; handy
//   for checking the renderer without a person at the keyboard.

#include <SFML/Graphics.hpp>

#include <chrono>
#include <cstdlib>
#include <iostream>
#include <string>

#include "renderer.hpp"
#include "tetris/autorepeat.hpp"
#include "tetris/game.hpp"

namespace {

struct Options {
    int level = 1;
    std::uint32_t seed = 0;
    bool seedGiven = false;
    std::string screenshot;
};

Options parseArgs(int argc, char** argv) {
    Options opt;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto value = [&]() -> std::string {
            if (i + 1 >= argc) {
                std::cerr << "missing value for " << arg << "\n";
                std::exit(2);
            }
            return argv[++i];
        };
        if (arg == "--level") {
            opt.level = std::max(1, std::min(20, std::stoi(value())));
        } else if (arg == "--seed") {
            opt.seed = static_cast<std::uint32_t>(std::stoul(value()));
            opt.seedGiven = true;
        } else if (arg == "--screenshot") {
            opt.screenshot = value();
        } else if (arg == "-h" || arg == "--help") {
            std::cout << "usage: tetris [--level N] [--seed N] [--screenshot FILE]\n";
            std::exit(0);
        } else {
            std::cerr << "unknown option " << arg << "\n";
            std::exit(2);
        }
    }
    if (!opt.seedGiven) {
        opt.seed = static_cast<std::uint32_t>(
            std::chrono::steady_clock::now().time_since_epoch().count());
    }
    return opt;
}

std::string flashFor(const tetris::LockEvent& e) {
    std::string text(tetris::clearName(e.kind));
    if (text.empty()) return {};
    if (e.backToBack) text = "B2B " + text;
    if (e.combo > 0) text += " " + std::to_string(e.combo) + " COMBO";
    return text;
}

// Plays a few scripted moves and saves the frame. Exercises hold, ghost and
// the HUD without needing a display server beyond an OpenGL context.
int renderScreenshot(const Options& opt) {
    tetris::GameConfig cfg;
    cfg.seed = opt.seedGiven ? opt.seed : 7;
    cfg.startLevel = opt.level;
    tetris::Game game(cfg);
    for (int i = 0; i < 6; ++i) {
        for (int m = 0; m < (i % 3); ++m) game.moveLeft();
        for (int m = 0; m < (i % 2) * 3; ++m) game.moveRight();
        if (i % 2) game.rotateCW();
        game.hardDrop();
    }
    game.hold();

    sf::RenderTexture texture;
    if (!texture.create(app::Renderer::windowWidth(), app::Renderer::windowHeight())) {
        std::cerr << "could not create an offscreen render target\n";
        return 1;
    }
    app::Renderer renderer(texture);
    renderer.draw(game, "", 0.f, 0);
    texture.display();
    if (!texture.getTexture().copyToImage().saveToFile(opt.screenshot)) return 1;
    std::cout << "wrote " << opt.screenshot << "\n";
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    const Options opt = parseArgs(argc, argv);
    if (!opt.screenshot.empty()) return renderScreenshot(opt);

    sf::RenderWindow window(sf::VideoMode(app::Renderer::windowWidth(), app::Renderer::windowHeight()),
                            "Tetris", sf::Style::Titlebar | sf::Style::Close);
    window.setVerticalSyncEnabled(true);
    window.setKeyRepeatEnabled(false);  // we do our own DAS/ARR

    tetris::GameConfig cfg;
    cfg.seed = opt.seed;
    cfg.startLevel = opt.level;
    tetris::Game game(cfg);
    app::Renderer renderer(window);

    // Typical guideline-ish handling: 167 ms DAS, 33 ms ARR, fast soft drop.
    tetris::AutoRepeat left(0.167, 0.033), right(0.167, 0.033), down(0.0, 0.03);

    std::string flash;
    float flashAlpha = 0.f;
    int highScore = 0;
    int seenLocks = 0;

    sf::Clock clock;
    constexpr double kStep = 1.0 / 120.0;  // fixed simulation step
    double accumulator = 0.0;

    while (window.isOpen()) {
        sf::Event event;
        while (window.pollEvent(event)) {
            if (event.type == sf::Event::Closed) window.close();
            if (event.type == sf::Event::LostFocus && game.state() == tetris::GameState::Playing) game.togglePause();
            if (event.type != sf::Event::KeyPressed) continue;
            switch (event.key.code) {
                case sf::Keyboard::Up:
                case sf::Keyboard::X: game.rotateCW(); break;
                case sf::Keyboard::Z:
                case sf::Keyboard::LControl:
                case sf::Keyboard::RControl: game.rotateCCW(); break;
                case sf::Keyboard::Space: game.hardDrop(); break;
                case sf::Keyboard::C:
                case sf::Keyboard::LShift:
                case sf::Keyboard::RShift: game.hold(); break;
                case sf::Keyboard::P:
                case sf::Keyboard::Escape: game.togglePause(); break;
                case sf::Keyboard::R:
                    highScore = std::max(highScore, game.score());
                    game.reset();
                    seenLocks = 0;
                    flashAlpha = 0.f;
                    break;
                default: break;
            }
        }

        const double frame = std::min(clock.restart().asSeconds(), 0.25f);
        accumulator += frame;
        while (accumulator >= kStep) {
            accumulator -= kStep;
            const bool playing = game.state() == tetris::GameState::Playing && window.hasFocus();
            const bool l = playing && sf::Keyboard::isKeyPressed(sf::Keyboard::Left);
            const bool r = playing && sf::Keyboard::isKeyPressed(sf::Keyboard::Right);
            // If both are held, the more recently pressed one wins in most
            // games; here we simply ignore both to keep it predictable.
            for (int n = left.update(l && !r, kStep); n > 0 && game.moveLeft(); --n) {}
            for (int n = right.update(r && !l, kStep); n > 0 && game.moveRight(); --n) {}
            const bool d = playing && sf::Keyboard::isKeyPressed(sf::Keyboard::Down);
            for (int n = down.update(d, kStep); n > 0 && game.softDrop(); --n) {}
            game.update(kStep);
        }

        // Start a flash whenever a lock with a name ("TETRIS") happens.
        if (game.piecesLocked() != seenLocks) {
            seenLocks = game.piecesLocked();
            if (game.lastLock()) {
                const std::string text = flashFor(*game.lastLock());
                if (!text.empty()) {
                    flash = text;
                    flashAlpha = 1.5f;
                }
            }
        }
        flashAlpha = std::max(0.f, flashAlpha - static_cast<float>(frame));

        renderer.draw(game, flash, flashAlpha, highScore);
        window.display();
    }
    return 0;
}
