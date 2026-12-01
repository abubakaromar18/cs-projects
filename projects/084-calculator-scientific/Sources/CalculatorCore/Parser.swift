/// Abstract syntax tree for a calculator expression.
public indirect enum Expr: Equatable {
    case number(Double)
    case variable(String)
    case unary(op: Character, operand: Expr)          // prefix '-' / '+'
    case binary(op: Character, lhs: Expr, rhs: Expr)  // + - * / % ^
    case factorial(Expr)                               // postfix '!'
    case call(name: String, args: [Expr])
}

/// A full input line: either a bare expression or an assignment `name = expr`.
public enum Statement: Equatable {
    case expression(Expr)
    case assignment(name: String, value: Expr)
}

/// Recursive-descent parser. Grammar, lowest to highest precedence:
///
///     statement := IDENT '=' expr | expr
///     expr      := term (('+' | '-') term)*
///     term      := unary (('*' | '/' | '%') unary | <implicit *> unary)*
///     unary     := ('-' | '+') unary | power
///     power     := postfix ('^' unary)?          // right-associative
///     postfix   := primary '!'*
///     primary   := NUMBER | IDENT '(' args? ')' | IDENT | '(' expr ')'
///
/// Because `unary` sits *above* `power`, `-2^2` parses as `-(2^2) = -4`, matching
/// standard mathematical convention, while `2^-1` still works because the exponent
/// is itself a `unary`. Implicit multiplication (`2pi`, `3(4+1)`, `2sin(x)`) is
/// recognised when a term is directly followed by an identifier or `(`.
public struct Parser {
    private let tokens: [PositionedToken]
    private var position = 0

    public init(tokens: [PositionedToken]) {
        self.tokens = tokens
    }

    /// Convenience: lex and parse a source string in one step.
    public static func parse(_ source: String) throws -> Statement {
        var lexer = Lexer(source)
        var parser = Parser(tokens: try lexer.tokenize())
        return try parser.parseStatement()
    }

    public mutating func parseStatement() throws -> Statement {
        guard !tokens.isEmpty else { throw CalculatorError.unexpectedEnd }
        // Assignment needs two tokens of lookahead: IDENT followed by '='.
        if tokens.count >= 2, case let .identifier(name) = tokens[0].token, tokens[1].token == .assign {
            position = 2
            let value = try parseExpr()
            try expectEnd()
            return .assignment(name: name, value: value)
        }
        let expr = try parseExpr()
        try expectEnd()
        return .expression(expr)
    }

    // MARK: - Grammar rules

    private mutating func parseExpr() throws -> Expr {
        var lhs = try parseTerm()
        while let op = peekOp(in: "+-") {
            advance()
            lhs = .binary(op: op, lhs: lhs, rhs: try parseTerm())
        }
        return lhs
    }

    private mutating func parseTerm() throws -> Expr {
        var lhs = try parseUnary()
        while true {
            if let op = peekOp(in: "*/%") {
                advance()
                lhs = .binary(op: op, lhs: lhs, rhs: try parseUnary())
            } else if startsImplicitOperand() {
                lhs = .binary(op: "*", lhs: lhs, rhs: try parseUnary())
            } else {
                return lhs
            }
        }
    }

    private mutating func parseUnary() throws -> Expr {
        if let op = peekOp(in: "+-") {
            advance()
            return .unary(op: op, operand: try parseUnary())
        }
        return try parsePower()
    }

    private mutating func parsePower() throws -> Expr {
        let base = try parsePostfix()
        if peekOp(in: "^") != nil {
            advance()
            return .binary(op: "^", lhs: base, rhs: try parseUnary())
        }
        return base
    }

    private mutating func parsePostfix() throws -> Expr {
        var expr = try parsePrimary()
        while peekOp(in: "!") != nil {
            advance()
            expr = .factorial(expr)
        }
        return expr
    }

    private mutating func parsePrimary() throws -> Expr {
        guard let current = peek() else { throw CalculatorError.unexpectedEnd }
        switch current.token {
        case let .number(value):
            advance()
            return .number(value)
        case let .identifier(name):
            advance()
            if peek()?.token == .leftParen {
                advance()
                var args: [Expr] = []
                if peek()?.token != .rightParen {
                    args.append(try parseExpr())
                    while peek()?.token == .comma {
                        advance()
                        args.append(try parseExpr())
                    }
                }
                try expect(.rightParen)
                return .call(name: name.lowercased(), args: args)
            }
            return .variable(name)
        case .leftParen:
            advance()
            let inner = try parseExpr()
            try expect(.rightParen)
            return inner
        default:
            throw CalculatorError.unexpectedToken(Parser.describe(current.token), at: current.offset)
        }
    }

    // MARK: - Token helpers

    private func peek() -> PositionedToken? {
        position < tokens.count ? tokens[position] : nil
    }

    private mutating func advance() { position += 1 }

    private func peekOp(in set: String) -> Character? {
        if case let .op(c)? = peek()?.token, set.contains(c) { return c }
        return nil
    }

    private func startsImplicitOperand() -> Bool {
        switch peek()?.token {
        case .identifier?, .leftParen?: return true
        default: return false
        }
    }

    private mutating func expect(_ token: Token) throws {
        guard let current = peek() else { throw CalculatorError.unexpectedEnd }
        guard current.token == token else {
            throw CalculatorError.unexpectedToken(Parser.describe(current.token), at: current.offset)
        }
        advance()
    }

    private func expectEnd() throws {
        if let extra = peek() {
            throw CalculatorError.unexpectedToken(Parser.describe(extra.token), at: extra.offset)
        }
    }

    static func describe(_ token: Token) -> String {
        switch token {
        case let .number(v): return "number \(v)"
        case let .identifier(n): return "'\(n)'"
        case let .op(c): return "'\(c)'"
        case .leftParen: return "'('"
        case .rightParen: return "')'"
        case .comma: return "','"
        case .assign: return "'='"
        }
    }
}
