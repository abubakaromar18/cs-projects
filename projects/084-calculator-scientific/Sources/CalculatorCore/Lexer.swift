/// Converts an input string into a flat list of tokens.
///
/// Numbers support decimals and scientific notation (`1.5e-3`). Identifiers are
/// ASCII letters/digits/underscores starting with a letter or underscore. The
/// symbols `×`, `÷`, `−` and `π` are accepted as friendly aliases, and `$N`
/// is shorthand for the history variable `_N`.
public struct Lexer {
    private let chars: [Character]
    private var index = 0

    public init(_ source: String) {
        self.chars = Array(source)
    }

    public mutating func tokenize() throws -> [PositionedToken] {
        var tokens: [PositionedToken] = []
        while index < chars.count {
            let c = chars[index]
            let start = index
            switch c {
            case " ", "\t", "\n", "\r":
                index += 1
            case "0"..."9", ".":
                tokens.append(PositionedToken(token: try lexNumber(), offset: start))
            case "+", "-", "*", "/", "^", "%", "!":
                tokens.append(PositionedToken(token: .op(c), offset: start)); index += 1
            case "×": tokens.append(PositionedToken(token: .op("*"), offset: start)); index += 1
            case "÷": tokens.append(PositionedToken(token: .op("/"), offset: start)); index += 1
            case "−": tokens.append(PositionedToken(token: .op("-"), offset: start)); index += 1
            case "π": tokens.append(PositionedToken(token: .identifier("pi"), offset: start)); index += 1
            case "(": tokens.append(PositionedToken(token: .leftParen, offset: start)); index += 1
            case ")": tokens.append(PositionedToken(token: .rightParen, offset: start)); index += 1
            case ",": tokens.append(PositionedToken(token: .comma, offset: start)); index += 1
            case "=": tokens.append(PositionedToken(token: .assign, offset: start)); index += 1
            case "$":
                // History recall: `$3` is the result of history entry 3, exposed as `_3`.
                index += 1
                var digits = ""
                while index < chars.count, chars[index].isASCII, chars[index].isNumber {
                    digits.append(chars[index]); index += 1
                }
                guard !digits.isEmpty else { throw CalculatorError.unexpectedCharacter("$", at: start) }
                tokens.append(PositionedToken(token: .identifier("_" + digits), offset: start))
            default:
                if c.isASCII && (c.isLetter || c == "_") {
                    tokens.append(PositionedToken(token: lexIdentifier(), offset: start))
                } else {
                    throw CalculatorError.unexpectedCharacter(c, at: start)
                }
            }
        }
        return tokens
    }

    private mutating func lexNumber() throws -> Token {
        let start = index
        var text = ""
        var sawDot = false
        while index < chars.count, chars[index].isASCII, chars[index].isNumber || chars[index] == "." {
            if chars[index] == "." {
                if sawDot { throw CalculatorError.malformedNumber(text + ".", at: start) }
                sawDot = true
            }
            text.append(chars[index]); index += 1
        }
        // Optional exponent: e/E, optional sign, at least one digit.
        if index < chars.count, chars[index] == "e" || chars[index] == "E" {
            var lookahead = index + 1
            if lookahead < chars.count, chars[lookahead] == "+" || chars[lookahead] == "-" { lookahead += 1 }
            if lookahead < chars.count, chars[lookahead].isASCII, chars[lookahead].isNumber {
                // It's an exponent; consume it.
                while index < lookahead { text.append(chars[index]); index += 1 }
                while index < chars.count, chars[index].isASCII, chars[index].isNumber {
                    text.append(chars[index]); index += 1
                }
            }
            // Otherwise leave `e` for the identifier lexer (e.g. `2e` → 2 * e).
        }
        guard let value = Double(text), text != "." else {
            throw CalculatorError.malformedNumber(text, at: start)
        }
        return .number(value)
    }

    private mutating func lexIdentifier() -> Token {
        var name = ""
        while index < chars.count, chars[index].isASCII,
              chars[index].isLetter || chars[index].isNumber || chars[index] == "_" {
            name.append(chars[index]); index += 1
        }
        return .identifier(name)
    }
}
