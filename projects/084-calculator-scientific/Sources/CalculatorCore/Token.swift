/// A lexical token produced by `Lexer`.
public enum Token: Equatable {
    case number(Double)
    case identifier(String)
    case op(Character)      // + - * / ^ % !
    case leftParen
    case rightParen
    case comma
    case assign             // =
}

/// A token together with its character offset in the source, used for error messages.
public struct PositionedToken: Equatable {
    public let token: Token
    public let offset: Int
}

/// Every error the engine can raise, each carrying enough context for a friendly message.
public enum CalculatorError: Error, Equatable, CustomStringConvertible {
    case unexpectedCharacter(Character, at: Int)
    case malformedNumber(String, at: Int)
    case unexpectedToken(String, at: Int)
    case unexpectedEnd
    case unknownIdentifier(String)
    case unknownFunction(String)
    case wrongArgumentCount(function: String, expected: Int, got: Int)
    case domainError(String)
    case divisionByZero
    case cannotAssignToConstant(String)

    public var description: String {
        switch self {
        case let .unexpectedCharacter(c, at): return "Unexpected character '\(c)' at position \(at + 1)"
        case let .malformedNumber(s, at): return "Malformed number '\(s)' at position \(at + 1)"
        case let .unexpectedToken(t, at): return "Unexpected \(t) at position \(at + 1)"
        case .unexpectedEnd: return "Unexpected end of expression"
        case let .unknownIdentifier(n): return "Unknown variable '\(n)'"
        case let .unknownFunction(n): return "Unknown function '\(n)'"
        case let .wrongArgumentCount(f, e, g): return "\(f)() expects \(e) argument(s), got \(g)"
        case let .domainError(msg): return "Math error: \(msg)"
        case .divisionByZero: return "Math error: division by zero"
        case let .cannotAssignToConstant(n): return "Cannot assign to constant '\(n)'"
        }
    }
}
