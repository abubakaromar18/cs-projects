import Foundation

/// One successfully evaluated line.
public struct HistoryEntry: Equatable {
    public let input: String
    public let result: Double
    /// Set when the line was an assignment (`x = 3`).
    public let assignedTo: String?
}

/// Stateful front end: owns variables, `ans`, the angle mode and the history.
///
/// Typical use:
///
///     let calc = Calculator()
///     try calc.evaluate("2 + 3")      // 5
///     try calc.evaluate("ans * 2")    // 10
///     try calc.evaluate("$1 + 1")     // 6  (recall history entry #1)
public final class Calculator {
    public private(set) var history: [HistoryEntry] = []
    public private(set) var variables: [String: Double] = [:]
    public var angleMode: AngleMode = .radians
    /// Oldest entries are dropped once the history grows beyond this.
    public let historyLimit: Int

    public init(angleMode: AngleMode = .radians, historyLimit: Int = 100) {
        self.angleMode = angleMode
        self.historyLimit = max(1, historyLimit)
    }

    /// The most recent result (0 before anything is evaluated).
    public var ans: Double { history.last?.result ?? 0 }

    @discardableResult
    public func evaluate(_ input: String) throws -> Double {
        let statement = try Parser.parse(input)
        let evaluator = Evaluator(angleMode: angleMode, variables: environment())

        let value: Double
        var assignedTo: String?
        switch statement {
        case let .expression(expr):
            value = try evaluator.evaluate(expr)
        case let .assignment(name, expr):
            guard Evaluator.constants[name] == nil, name != "ans" else {
                throw CalculatorError.cannotAssignToConstant(name)
            }
            value = try evaluator.evaluate(expr)
            assignedTo = name
        }

        guard value.isFinite else {
            throw CalculatorError.domainError("result is not a finite number")
        }
        if let name = assignedTo { variables[name] = value }
        record(HistoryEntry(input: input, result: value, assignedTo: assignedTo))
        return value
    }

    /// Variables visible to an expression: user variables, `ans`, and `_1`, `_2`, …
    /// for history recall
    /// (users can also type these as `$1`, `$2`, …; the lexer rewrites them).
    private func environment() -> [String: Double] {
        var env = variables
        env["ans"] = ans
        for (i, entry) in history.enumerated() {
            env["_\(i + 1)"] = entry.result
        }
        return env
    }

    private func record(_ entry: HistoryEntry) {
        history.append(entry)
        if history.count > historyLimit {
            history.removeFirst(history.count - historyLimit)
        }
    }

    public func clearHistory() { history.removeAll() }
    public func clearVariables() { variables.removeAll() }

    /// Formats a result for display: integers without a decimal point, other values
    /// to 12 significant digits (which hides binary floating-point noise such as
    /// `0.1 + 0.2 = 0.30000000000000004`), and tiny round-off like `sin(pi)` as 0.
    public static func format(_ value: Double) -> String {
        if abs(value) < 1e-12 { return "0" }
        if value == value.rounded(), abs(value) < 1e15 {
            return String(Int64(value))
        }
        return String(format: "%.12g", value)
    }
}
