// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "ScientificCalculator",
    products: [
        .library(name: "CalculatorCore", targets: ["CalculatorCore"]),
        .executable(name: "calc", targets: ["calc"]),
    ],
    targets: [
        // Pure, UI-free engine: lexer, parser, AST, evaluator, history.
        .target(name: "CalculatorCore"),
        // Thin interactive REPL on top of the engine.
        .executableTarget(name: "calc", dependencies: ["CalculatorCore"]),
        .testTarget(name: "CalculatorCoreTests", dependencies: ["CalculatorCore"]),
    ]
)
