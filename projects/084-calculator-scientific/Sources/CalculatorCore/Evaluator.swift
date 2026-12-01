import Foundation

/// How trigonometric functions interpret their arguments.
public enum AngleMode: String, CaseIterable {
    case radians = "rad"
    case degrees = "deg"
}

/// Walks an `Expr` tree and computes its value.
///
/// The evaluator is a pure function of (tree, environment, angle mode); it never
/// mutates state, which keeps it trivially testable. State lives in `Calculator`.
public struct Evaluator {
    public var angleMode: AngleMode
    public var variables: [String: Double]

    /// Built-in, read-only constants.
    public static let constants: [String: Double] = [
        "pi": Double.pi,
        "e": M_E,
        "tau": 2 * Double.pi,
        "phi": (1 + 5.0.squareRoot()) / 2,
    ]

    public init(angleMode: AngleMode = .radians, variables: [String: Double] = [:]) {
        self.angleMode = angleMode
        self.variables = variables
    }

    public func evaluate(_ expr: Expr) throws -> Double {
        switch expr {
        case let .number(v):
            return v
        case let .variable(name):
            if let v = Evaluator.constants[name] ?? variables[name] { return v }
            throw CalculatorError.unknownIdentifier(name)
        case let .unary(op, operand):
            let v = try evaluate(operand)
            return op == "-" ? -v : v
        case let .binary(op, lhs, rhs):
            return try applyBinary(op, try evaluate(lhs), try evaluate(rhs))
        case let .factorial(inner):
            return try Evaluator.factorial(try evaluate(inner))
        case let .call(name, args):
            return try callFunction(name, args.map(evaluate))
        }
    }

    // MARK: - Operators

    private func applyBinary(_ op: Character, _ a: Double, _ b: Double) throws -> Double {
        switch op {
        case "+": return a + b
        case "-": return a - b
        case "*": return a * b
        case "/":
            guard b != 0 else { throw CalculatorError.divisionByZero }
            return a / b
        case "%":
            guard b != 0 else { throw CalculatorError.divisionByZero }
            return a.truncatingRemainder(dividingBy: b)
        case "^":
            let result = pow(a, b)
            if result.isNaN { throw CalculatorError.domainError("\(a)^\(b) is not a real number") }
            return result
        default:
            fatalError("Parser produced unknown operator \(op)")
        }
    }

    /// n! for non-negative integers (exact loop), Γ(n+1) for other reals.
    public static func factorial(_ n: Double) throws -> Double {
        if n < 0 && n == n.rounded() {
            throw CalculatorError.domainError("factorial of negative integer \(Int(n))")
        }
        if n == n.rounded() && n <= 170 {
            var result = 1.0
            var i = 2.0
            while i <= n { result *= i; i += 1 }
            return result
        }
        return tgamma(n + 1)
    }

    // MARK: - Functions

    private func toRadians(_ x: Double) -> Double {
        angleMode == .degrees ? x * .pi / 180 : x
    }

    private func fromRadians(_ x: Double) -> Double {
        angleMode == .degrees ? x * 180 / .pi : x
    }

    private func callFunction(_ name: String, _ args: [Double]) throws -> Double {
        func arity(_ n: Int) throws {
            guard args.count == n else {
                throw CalculatorError.wrongArgumentCount(function: name, expected: n, got: args.count)
            }
        }
        func domain(_ ok: Bool, _ message: @autoclosure () -> String) throws {
            if !ok { throw CalculatorError.domainError(message()) }
        }

        switch name {
        // Trigonometry (respects angle mode).
        case "sin": try arity(1); return sin(toRadians(args[0]))
        case "cos": try arity(1); return cos(toRadians(args[0]))
        case "tan": try arity(1); return tan(toRadians(args[0]))
        case "asin":
            try arity(1); try domain(abs(args[0]) <= 1, "asin is defined on [-1, 1]")
            return fromRadians(asin(args[0]))
        case "acos":
            try arity(1); try domain(abs(args[0]) <= 1, "acos is defined on [-1, 1]")
            return fromRadians(acos(args[0]))
        case "atan": try arity(1); return fromRadians(atan(args[0]))
        case "atan2": try arity(2); return fromRadians(atan2(args[0], args[1]))
        // Hyperbolic.
        case "sinh": try arity(1); return sinh(args[0])
        case "cosh": try arity(1); return cosh(args[0])
        case "tanh": try arity(1); return tanh(args[0])
        // Roots, powers, logs.
        case "sqrt":
            try arity(1); try domain(args[0] >= 0, "sqrt of negative number")
            return args[0].squareRoot()
        case "cbrt": try arity(1); return cbrt(args[0])
        case "exp": try arity(1); return exp(args[0])
        case "ln":
            try arity(1); try domain(args[0] > 0, "ln requires a positive argument")
            return log(args[0])
        case "log":
            // log(x) is base 10; log(x, b) is base b.
            guard args.count == 1 || args.count == 2 else {
                throw CalculatorError.wrongArgumentCount(function: name, expected: 1, got: args.count)
            }
            try domain(args[0] > 0, "log requires a positive argument")
            if args.count == 1 { return log10(args[0]) }
            try domain(args[1] > 0 && args[1] != 1, "log base must be positive and not 1")
            return log(args[0]) / log(args[1])
        case "log2":
            try arity(1); try domain(args[0] > 0, "log2 requires a positive argument")
            return log2(args[0])
        // Rounding and misc.
        case "abs": try arity(1); return abs(args[0])
        case "floor": try arity(1); return floor(args[0])
        case "ceil": try arity(1); return ceil(args[0])
        case "round": try arity(1); return args[0].rounded()
        case "hypot": try arity(2); return hypot(args[0], args[1])
        case "min", "max":
            guard !args.isEmpty else {
                throw CalculatorError.wrongArgumentCount(function: name, expected: 1, got: 0)
            }
            return name == "min" ? args.min()! : args.max()!
        // Combinatorics.
        case "ncr", "npr":
            try arity(2)
            let (n, r) = (args[0], args[1])
            try domain(n >= 0 && r >= 0 && r <= n && n == n.rounded() && r == r.rounded(),
                       "\(name)(n, r) needs integers 0 ≤ r ≤ n")
            // Multiplicative formula avoids overflowing n! for large n.
            var result = 1.0
            var i = 0.0
            while i < r {
                result *= (n - i)
                if name == "ncr" { result /= (i + 1) }
                i += 1
            }
            return result.rounded()
        default:
            throw CalculatorError.unknownFunction(name)
        }
    }

    /// Names of all built-in functions, for help text and completion.
    public static let functionNames = [
        "sin", "cos", "tan", "asin", "acos", "atan", "atan2",
        "sinh", "cosh", "tanh", "sqrt", "cbrt", "exp", "ln", "log", "log2",
        "abs", "floor", "ceil", "round", "hypot", "min", "max", "ncr", "npr",
    ]
}
