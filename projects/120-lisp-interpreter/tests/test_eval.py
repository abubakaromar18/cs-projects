import pytest

from schemy import Interpreter, SchemeError, capture_output


@pytest.fixture
def run():
    interp = Interpreter()
    return interp.run_to_string


@pytest.mark.parametrize(
    "src, expected",
    [
        ("(+ 1 2 3)", "6"),
        ("(- 10)", "-10"),
        ("(- 10 3 2)", "5"),
        ("(* 2 3 4)", "24"),
        ("(/ 12 4)", "3"),
        ("(/ 1 2)", "0.5"),
        ("(quotient -7 2)", "-3"),
        ("(remainder -7 2)", "-1"),
        ("(modulo -7 2)", "1"),
        ("(< 1 2 3)", "#t"),
        ("(< 1 3 2)", "#f"),
        ("(sqrt 16)", "4"),
        ("(expt 2 100)", "1267650600228229401496703205376"),
        ("(max 1 7 3)", "7"),
    ],
)
def test_arithmetic(run, src, expected):
    assert run(src) == expected


def test_define_and_lookup(run):
    assert run("(define x 10) (* x x)") == "100"


def test_unbound_variable(run):
    with pytest.raises(SchemeError, match="unbound variable: nope"):
        run("nope")


def test_if_and_truthiness(run):
    # Only #f is false in Scheme: 0 and '() are true.
    assert run("(if 0 'yes 'no)") == "yes"
    assert run("(if '() 'yes 'no)") == "yes"
    assert run("(if #f 'yes 'no)") == "no"


def test_lambda_and_define_shorthand(run):
    assert run("((lambda (x y) (+ x y)) 3 4)") == "7"
    assert run("(define (sq x) (* x x)) (sq 9)") == "81"


def test_variadic_lambdas(run):
    assert run("((lambda args args) 1 2 3)") == "(1 2 3)"
    assert run("((lambda (a . rest) (list a rest)) 1 2 3)") == "(1 (2 3))"
    assert run("(define (f . xs) (length xs)) (f)") == "0"


def test_arity_errors(run):
    run("(define (f a b) a)")
    with pytest.raises(SchemeError, match="expected 2"):
        run("(f 1)")
    with pytest.raises(SchemeError, match="wrong number"):
        run("(car)")


def test_closures_capture_environment(run):
    run(
        """
        (define (make-counter)
          (let ((n 0))
            (lambda () (set! n (+ n 1)) n)))
        (define c1 (make-counter))
        (define c2 (make-counter))
        (c1) (c1)
        """
    )
    assert run("(list (c1) (c2))") == "(3 1)"


def test_closures_share_mutable_state(run):
    run(
        """
        (define (make-account balance)
          (define (deposit x) (set! balance (+ balance x)) balance)
          (define (get) balance)
          (lambda (msg) (if (eq? msg 'deposit) deposit get)))
        (define acc (make-account 100))
        ((acc 'deposit) 50)
        """
    )
    assert run("((acc 'get))") == "150"


def test_lexical_not_dynamic_scope(run):
    run("(define x 'global) (define (f) x) (define (g) (let ((x 'local)) (f)))")
    assert run("(g)") == "global"


def test_set_requires_existing_binding(run):
    with pytest.raises(SchemeError, match="unbound"):
        run("(set! undefined-thing 1)")


def test_let_forms(run):
    assert run("(let ((a 1) (b 2)) (+ a b))") == "3"
    assert run("(let* ((a 1) (b (+ a 1))) (* a b))") == "2"
    assert run(
        "(letrec ((ev? (lambda (n) (if (= n 0) #t (od? (- n 1))))) (od? (lambda (n) (if (= n 0) #f (ev? (- n 1)))))) (ev? 10))"
    ) == "#t"


def test_named_let(run):
    assert run("(let loop ((i 0) (acc '())) (if (= i 3) (reverse acc) (loop (+ i 1) (cons i acc))))") == "(0 1 2)"


def test_cond_case_and_or(run):
    assert run("(cond ((> 1 2) 'a) ((< 1 2) 'b) (else 'c))") == "b"
    assert run("(cond (#f 1) (else 2))") == "2"
    assert run("(cond ((assv 2 '((1 . one) (2 . two))) => cdr))") == "two"
    assert run("(case 3 ((1 2) 'low) ((3 4) 'mid) (else 'high))") == "mid"
    assert run("(and 1 2 3)") == "3"
    assert run("(and 1 #f 3)") == "#f"
    assert run("(or #f 2)") == "2"
    assert run("(and)") == "#t" and run("(or)") == "#f"


def test_when_unless_begin(run):
    assert run("(when (> 2 1) 'a 'b)") == "b"
    assert run("(unless (> 2 1) 'a)") == "#<unspecified>"
    assert run("(begin 1 2 3)") == "3"


def test_quote_and_quasiquote(run):
    assert run("'(a b c)") == "(a b c)"
    assert run("(let ((x 5) (xs '(1 2))) `(x ,x ,@xs end))") == "(x 5 1 2 end)"
    assert run("`(1 `(2 ,(3 ,(+ 1 3))))") == "(1 `(2 ,(3 4)))"


def test_list_library(run):
    assert run("(map + '(1 2 3) '(10 20 30))") == "(11 22 33)"
    assert run("(filter odd? (iota 10))") == "(1 3 5 7 9)"
    assert run("(fold-left - 0 '(1 2 3))") == "-6"
    assert run("(fold-right cons '() '(1 2 3))") == "(1 2 3)"
    assert run("(reduce + 0 '(1 2 3 4))") == "10"
    assert run("(append '(1) '(2 3) '() '(4))") == "(1 2 3 4)"
    assert run("(apply + 1 2 '(3 4))") == "10"
    assert run("(sort '(3 1 2) <)") == "(1 2 3)"
    assert run("(list-ref '(a b c) 2)") == "c"
    assert run("(member '(1) '(0 (1) 2))") == "((1) 2)"
    assert run("(assoc \"b\" '((\"a\" . 1) (\"b\" . 2)))") == '("b" . 2)'


def test_equality(run):
    assert run("(eq? 'a 'a)") == "#t"
    assert run("(eqv? 1 1.0)") == "#f"
    assert run("(equal? '(1 (2 \"x\")) '(1 (2 \"x\")))") == "#t"
    assert run("(eq? (list 1) (list 1))") == "#f"


def test_strings(run):
    assert run('(string-append "foo" "bar")') == '"foobar"'
    assert run('(string-length "hello")') == "5"
    assert run('(substring "hello" 1 3)') == '"el"'
    assert run("(symbol->string 'abc)") == '"abc"'
    assert run('(string->number "42")') == "42"
    assert run('(string->number "nope")') == "#f"


def test_display_output():
    out = capture_output('(display "x = ") (display 42) (newline) (write "q")')
    assert out == 'x = 42\n"q"'


def test_error_primitive(run):
    with pytest.raises(SchemeError, match="bad thing: 1 foo"):
        run("(error \"bad thing\" 1 'foo)")


def test_type_errors_are_scheme_errors(run):
    with pytest.raises(SchemeError, match="expected a number"):
        run("(+ 1 'a)")
    with pytest.raises(SchemeError, match="expected a pair"):
        run("(car '())")
    with pytest.raises(SchemeError, match="not a procedure"):
        run("(5 3)")
    with pytest.raises(SchemeError, match="division by zero"):
        run("(/ 1 0)")


def test_malformed_special_forms(run):
    for src in ["(if)", "(when)", "(lambda)", "(define)", "(let ((1 2)) 1)", "(quote)"]:
        with pytest.raises(SchemeError):
            run(src)


def test_eval(run):
    assert run("(eval '(+ 1 2))") == "3"


def test_higher_order_compose(run):
    run("(define (compose f g) (lambda (x) (f (g x))))")
    assert run("((compose car cdr) '(1 2 3))") == "2"
