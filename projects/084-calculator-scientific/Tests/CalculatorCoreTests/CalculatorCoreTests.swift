import XCTest
@testable import CalculatorCore

final class LexerTests: XCTestCase {
    private func tokens(_ s: String) throws -> [Token] {
        var lexer = Lexer(s)
        return try lexer.tokenize().map(\.token)
    }

    func testNumbersAndOperators() throws {
        XCTAssertEqual(try tokens("1 + 2.5*3"),
                       [.number(1), .op("+"), .number(2.5), .op("*"), .number(3)])
    }

    func testScientificNotation() throws {
        XCTAssertEqual(try tokens("1.5e3"), [.number(1500)])
        XCTAssertEqual(try tokens("2E-2"), [.number(0.02)])
        // `2e` with no exponent digits is 2 followed by the constant e.
        XCTAssertEqual(try tokens("2e"), [.number(2), .identifier("e")])
    }

    func testUnicodeAliasesAndHistoryRecall() throws {
        XCTAssertEqual(try tokens("6×π÷2−1"),
                       [.number(6), .op("*"), .identifier("pi"), .op("/"), .number(2), .op("-"), .number(1)])
        XCTAssertEqual(try tokens("$12"), [.identifier("_12")])
    }

    func testRejectsBadInput() {
        XCTAssertThrowsError(try tokens("2 # 3")) { error in
            XCTAssertEqual(error as? CalculatorError, .unexpectedCharacter("#", at: 2))
        }
        XCTAssertThrowsError(try tokens("1.2.3"))
        XCTAssertThrowsError(try tokens("$x"))
    }
}

final class ParserTests: XCTestCase {
    func testPrecedence() throws {
        XCTAssertEqual(try Parser.parse("1 + 2 * 3"),
                       .expression(.binary(op: "+", lhs: .number(1),
                                           rhs: .binary(op: "*", lhs: .number(2), rhs: .number(3)))))
    }

    func testPowerIsRightAssociativeAndBindsTighterThanUnaryMinus() throws {
        XCTAssertEqual(try Parser.parse("2^3^2"),
                       .expression(.binary(op: "^", lhs: .number(2),
                                           rhs: .binary(op: "^", lhs: .number(3), rhs: .number(2)))))
        XCTAssertEqual(try Parser.parse("-2^2"),
                       .expression(.unary(op: "-", operand: .binary(op: "^", lhs: .number(2), rhs: .number(2)))))
    }

    func testAssignmentAndCalls() throws {
        XCTAssertEqual(try Parser.parse("x = max(1, 2)"),
                       .assignment(name: "x", value: .call(name: "max", args: [.number(1), .number(2)])))
    }

    func testImplicitMultiplication() throws {
        XCTAssertEqual(try Parser.parse("2pi"),
                       .expression(.binary(op: "*", lhs: .number(2), rhs: .variable("pi"))))
    }

    func testSyntaxErrors() {
        XCTAssertThrowsError(try Parser.parse("")) { XCTAssertEqual($0 as? CalculatorError, .unexpectedEnd) }
        XCTAssertThrowsError(try Parser.parse("(1 + 2")) { XCTAssertEqual($0 as? CalculatorError, .unexpectedEnd) }
        XCTAssertThrowsError(try Parser.parse("1 +")) { XCTAssertEqual($0 as? CalculatorError, .unexpectedEnd) }
        XCTAssertThrowsError(try Parser.parse("1 2")) {
            XCTAssertEqual($0 as? CalculatorError, .unexpectedToken("number 2.0", at: 2))
        }
        XCTAssertThrowsError(try Parser.parse("* 3"))
    }
}

final class CalculatorTests: XCTestCase {
    private var calc: Calculator!

    override func setUp() {
        super.setUp()
        calc = Calculator()
    }

    private func eval(_ s: String) throws -> Double { try calc.evaluate(s) }

    func testArithmetic() throws {
        XCTAssertEqual(try eval("1 + 2 * 3"), 7)
        XCTAssertEqual(try eval("(1 + 2) * 3"), 9)
        XCTAssertEqual(try eval("10 / 4"), 2.5)
        XCTAssertEqual(try eval("10 % 3"), 1)
        XCTAssertEqual(try eval("2^10"), 1024)
        XCTAssertEqual(try eval("2^3^2"), 512)
        XCTAssertEqual(try eval("-2^2"), -4)
        XCTAssertEqual(try eval("2^-1"), 0.5)
        XCTAssertEqual(try eval("--3"), 3)
    }

    func testFactorial() throws {
        XCTAssertEqual(try eval("5!"), 120)
        XCTAssertEqual(try eval("0!"), 1)
        XCTAssertEqual(try eval("3!!"), 720)
        XCTAssertEqual(try eval("0.5!"), (Double.pi.squareRoot() / 2), accuracy: 1e-12) // Γ(1.5)
        XCTAssertThrowsError(try eval("(-3)!"))
        XCTAssertThrowsError(try eval("200!")) // overflows to infinity
    }

    func testFunctionsAndConstants() throws {
        XCTAssertEqual(try eval("sqrt(16)"), 4)
        XCTAssertEqual(try eval("log(1000)"), 3, accuracy: 1e-12)
        XCTAssertEqual(try eval("log(8, 2)"), 3, accuracy: 1e-12)
        XCTAssertEqual(try eval("ln(e)"), 1, accuracy: 1e-12)
        XCTAssertEqual(try eval("sin(pi/2)"), 1, accuracy: 1e-12)
        XCTAssertEqual(try eval("cos(0)"), 1)
        XCTAssertEqual(try eval("2pi"), 2 * .pi)
        XCTAssertEqual(try eval("3(4+1)"), 15)
        XCTAssertEqual(try eval("max(3, 9, 4)"), 9)
        XCTAssertEqual(try eval("nCr(5, 2)"), 10)
        XCTAssertEqual(try eval("nPr(5, 2)"), 20)
        XCTAssertEqual(try eval("hypot(3, 4)"), 5)
        XCTAssertEqual(try eval("abs(-7.5)"), 7.5)
    }

    func testDegreeMode() throws {
        calc.angleMode = .degrees
        XCTAssertEqual(try eval("sin(30)"), 0.5, accuracy: 1e-12)
        XCTAssertEqual(try eval("cos(180)"), -1, accuracy: 1e-12)
        XCTAssertEqual(try eval("asin(1)"), 90, accuracy: 1e-12)
    }

    func testMathErrors() {
        XCTAssertThrowsError(try eval("1/0")) { XCTAssertEqual($0 as? CalculatorError, .divisionByZero) }
        XCTAssertThrowsError(try eval("sqrt(-1)"))
        XCTAssertThrowsError(try eval("ln(0)"))
        XCTAssertThrowsError(try eval("asin(2)"))
        XCTAssertThrowsError(try eval("(-8)^0.5"))
        XCTAssertThrowsError(try eval("foo(1)")) { XCTAssertEqual($0 as? CalculatorError, .unknownFunction("foo")) }
        XCTAssertThrowsError(try eval("y + 1")) { XCTAssertEqual($0 as? CalculatorError, .unknownIdentifier("y")) }
        XCTAssertThrowsError(try eval("sin(1, 2)")) {
            XCTAssertEqual($0 as? CalculatorError, .wrongArgumentCount(function: "sin", expected: 1, got: 2))
        }
    }

    func testVariablesAnsAndHistory() throws {
        XCTAssertEqual(try eval("x = 3 * 4"), 12)
        XCTAssertEqual(try eval("x + 1"), 13)
        XCTAssertEqual(try eval("ans * 2"), 26)
        XCTAssertEqual(try eval("$1 + $2"), 25)
        XCTAssertEqual(calc.history.count, 4)
        XCTAssertEqual(calc.history[0], HistoryEntry(input: "x = 3 * 4", result: 12, assignedTo: "x"))
        XCTAssertEqual(calc.variables, ["x": 12])
        XCTAssertThrowsError(try eval("pi = 3")) {
            XCTAssertEqual($0 as? CalculatorError, .cannotAssignToConstant("pi"))
        }
        // Failed evaluations are not recorded.
        XCTAssertEqual(calc.history.count, 4)
    }

    func testHistoryLimit() throws {
        let small = Calculator(historyLimit: 3)
        for i in 1...5 { try small.evaluate("\(i)") }
        XCTAssertEqual(small.history.map(\.result), [3, 4, 5])
        XCTAssertEqual(small.ans, 5)
    }

    func testFormatting() {
        XCTAssertEqual(Calculator.format(42), "42")
        XCTAssertEqual(Calculator.format(-3), "-3")
        XCTAssertEqual(Calculator.format(0.1 + 0.2), "0.3")
        XCTAssertEqual(Calculator.format(sin(Double.pi)), "0")
        XCTAssertEqual(Calculator.format(1.0 / 3.0), "0.333333333333")
        XCTAssertEqual(Calculator.format(6.02e23), "6.02e+23")
    }
}
