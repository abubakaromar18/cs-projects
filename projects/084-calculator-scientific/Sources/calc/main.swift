import CalculatorCore
import Foundation

// Interactive REPL. Also accepts an expression as command-line arguments for
// one-shot use:   swift run calc "sqrt(2) * 3"

let calculator = Calculator()

let helpText = """
Scientific calculator — type an expression and press Enter.

  Operators   + - * / % ^ !   (also × ÷ −), parentheses, implicit 2pi / 3(4+1)
  Constants   pi (π), e, tau, phi
  Functions   \(Evaluator.functionNames.joined(separator: " "))
  Variables   x = 3 * 4      then use x;  ans = last result
  History     $N recalls result N

Commands: :help  :history  :vars  :deg  :rad  :clear  :quit
"""

/// Handles a `:command`. Returns false when the REPL should exit.
func runCommand(_ command: String) -> Bool {
    switch command {
    case ":q", ":quit", ":exit":
        return false
    case ":h", ":help":
        print(helpText)
    case ":history":
        if calculator.history.isEmpty { print("(empty)") }
        for (i, entry) in calculator.history.enumerated() {
            let number = String(i + 1)
            let padded = String(repeating: " ", count: max(0, 3 - number.count)) + number
            print("\(padded)  \(entry.input) = \(Calculator.format(entry.result))")
        }
    case ":vars":
        if calculator.variables.isEmpty { print("(no variables)") }
        for (name, value) in calculator.variables.sorted(by: { $0.key < $1.key }) {
            print("  \(name) = \(Calculator.format(value))")
        }
    case ":deg":
        calculator.angleMode = .degrees; print("Angle mode: degrees")
    case ":rad":
        calculator.angleMode = .radians; print("Angle mode: radians")
    case ":clear":
        calculator.clearHistory(); calculator.clearVariables(); print("Cleared history and variables")
    default:
        print("Unknown command \(command) — try :help")
    }
    return true
}

/// Evaluates one line and prints the result or a friendly error.
func evaluateAndPrint(_ line: String) {
    do {
        let value = try calculator.evaluate(line)
        let label = calculator.history.last?.assignedTo.map { "\($0) = " } ?? "= "
        print(label + Calculator.format(value))
    } catch let error as CalculatorError {
        print("Error: \(error)")
    } catch {
        print("Error: \(error)")
    }
}

let args = CommandLine.arguments.dropFirst()
if !args.isEmpty {
    evaluateAndPrint(args.joined(separator: " "))
    exit(calculator.history.isEmpty ? 1 : 0)
}

print("Scientific Calculator (\(calculator.angleMode.rawValue) mode). Type :help for help.")
while true {
    print("> ", terminator: "")
    fflush(stdout)
    guard let raw = readLine() else { break }   // EOF (Ctrl-D)
    let line = raw.trimmingCharacters(in: .whitespaces)
    if line.isEmpty { continue }
    if line.hasPrefix(":") {
        if !runCommand(line.lowercased()) { break }
    } else {
        evaluateAndPrint(line)
    }
}
