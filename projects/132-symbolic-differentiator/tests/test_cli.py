import io

from symdiff.cli import build_parser, main, repl


def run(capsys, *argv):
    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, out.strip(), err.strip()


def test_basic(capsys):
    assert run(capsys, "x^2*sin(x)") == (0, "x^2*cos(x) + 2*x*sin(x)", "")


def test_partials(capsys):
    code, out, _ = run(capsys, "x^2*y", "-x", "x", "-x", "y")
    assert code == 0
    assert out.splitlines() == ["d/dx: 2*x*y", "d/dy: x^2"]


def test_order_and_at(capsys):
    code, out, _ = run(capsys, "x^5", "-n", "3", "--at", "x=2")
    assert (code, out) == (0, "60*x^2    = 240")


def test_at_accepts_expressions(capsys):
    _, out, _ = run(capsys, "sin(x)", "--at", "x=pi/3")
    assert out == "cos(x)    = 0.5"


def test_simplify_only(capsys):
    assert run(capsys, "2x + 3x - x*x/x", "--simplify")[1] == "4*x"


def test_taylor(capsys):
    assert run(capsys, "exp(x)", "--taylor", "2")[1] == "x^2/2 + x + 1"


def test_latex(capsys):
    assert run(capsys, "x^3", "--latex")[1] == r"3 \cdot x^{2}"


def test_no_simplify_shows_raw_tree(capsys):
    out = run(capsys, "x^2", "--no-simplify")[1]
    assert out != "2*x" and "x" in out


def test_errors(capsys):
    code, _, err = run(capsys, "x*y")
    assert code == 1 and "several variables" in err
    code, _, err = run(capsys, "x +")
    assert code == 1 and "end of input" in err
    code, _, err = run(capsys, "x^2", "--at", "y=1")
    assert code == 1 and "no value given for variable 'x'" in err
    code, _, err = run(capsys, "x", "-n", "-1")
    assert code == 2


def test_constant_expression(capsys):
    assert run(capsys, "42")[1] == "0"


def test_repl():
    args = build_parser().parse_args([])
    stdin = io.StringIO("x^2\nsin(\nln(x)\n\n")
    stdout = io.StringIO()
    assert repl(args, stdin=stdin, stdout=stdout) == 0
    lines = stdout.getvalue().splitlines()
    assert lines[0] == "2*x"
    assert lines[1].startswith("error:")
    assert lines[2] == "1/x"


def test_leading_minus_needs_double_dash(capsys):
    assert run(capsys, "--", "-x^2 + 3x")[1] == "-2*x + 3"
