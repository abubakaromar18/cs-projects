"""Recursive-descent parser for SQL SELECT statements.

Statement-level structure (clauses, joins, select lists) is parsed by plain
recursive descent: one method per grammar rule. Expressions use *precedence
climbing* (a Pratt-style loop), which handles operator precedence and
associativity without one grammar rule per precedence level.

Grammar (EBNF, keywords upper-case)::

    statement   = select [";"] EOF
    select      = SELECT [DISTINCT | ALL] select_item {"," select_item}
                  [FROM from_item {"," from_item}]
                  [WHERE expr]
                  [GROUP BY expr {"," expr}] [HAVING expr]
                  [ORDER BY order_item {"," order_item}]
                  [LIMIT expr [OFFSET expr] | OFFSET expr]
    select_item = "*" | ident "." "*" | expr [[AS] ident]
    from_item   = table_primary { join_kind JOIN table_primary [join_cond] }
    join_kind   = [INNER] | LEFT [OUTER] | RIGHT [OUTER] | FULL [OUTER] | CROSS
    join_cond   = ON expr | USING "(" ident {"," ident} ")"
    table_primary = ident ["." ident] [[AS] ident] | "(" select ")" [AS] ident
    order_item  = expr [ASC | DESC] [NULLS (FIRST | LAST)]

Expression precedence, loosest to tightest::

    1 OR   2 AND   3 NOT (prefix)
    4 = <> != < <= > >=  IS [NOT] NULL  [NOT] IN/BETWEEN/LIKE
    5 ||   6 + -   7 * / %   8 unary + -
"""

from __future__ import annotations

from typing import Callable, TypeVar

from .errors import SQLSyntaxError
from .lexer import Token, TokenType, tokenize
from .nodes import (
    Between,
    Binary,
    Case,
    Column,
    Exists,
    FuncCall,
    InList,
    InSubquery,
    IsNull,
    Join,
    Like,
    Literal,
    Node,
    OrderItem,
    ScalarSubquery,
    Select,
    SelectItem,
    Star,
    SubqueryRef,
    TableRef,
    Unary,
    WhenClause,
)

T = TypeVar("T")

PREC_OR = 1
PREC_AND = 2
PREC_NOT = 3
PREC_CMP = 4
PREC_CONCAT = 5
PREC_ADD = 6
PREC_MUL = 7
PREC_UNARY = 8

#: Binding power of every left-associative binary operator.
BINARY_PRECEDENCE = {
    "OR": PREC_OR,
    "AND": PREC_AND,
    "=": PREC_CMP,
    "<>": PREC_CMP,
    "<": PREC_CMP,
    "<=": PREC_CMP,
    ">": PREC_CMP,
    ">=": PREC_CMP,
    "||": PREC_CONCAT,
    "+": PREC_ADD,
    "-": PREC_ADD,
    "*": PREC_MUL,
    "/": PREC_MUL,
    "%": PREC_MUL,
}


class Parser:
    def __init__(self, source: str):
        self.source = source
        self.tokens = tokenize(source)
        self.pos = 0

    # -- token-stream helpers -----------------------------------------------------

    @property
    def cur(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, k: int = 1) -> Token:
        return self.tokens[min(self.pos + k, len(self.tokens) - 1)]

    def advance(self) -> Token:
        tok = self.cur
        if tok.type is not TokenType.EOF:
            self.pos += 1
        return tok

    def at_kw(self, *keywords: str) -> bool:
        return self.cur.type is TokenType.KEYWORD and self.cur.value in keywords

    def at_op(self, *ops: str) -> bool:
        return self.cur.type is TokenType.OP and self.cur.value in ops

    def at_punct(self, p: str) -> bool:
        return self.cur.type is TokenType.PUNCT and self.cur.value == p

    def accept_kw(self, keyword: str) -> bool:
        if self.at_kw(keyword):
            self.advance()
            return True
        return False

    def accept_punct(self, p: str) -> bool:
        if self.at_punct(p):
            self.advance()
            return True
        return False

    def expect_kw(self, keyword: str) -> Token:
        if not self.at_kw(keyword):
            raise self.error(f"expected {keyword}, got {self.cur.describe()}")
        return self.advance()

    def expect_punct(self, p: str) -> Token:
        if not self.at_punct(p):
            raise self.error(f"expected '{p}', got {self.cur.describe()}")
        return self.advance()

    def expect_ident(self, what: str) -> str:
        if self.cur.type is not TokenType.IDENT:
            hint = ""
            if self.cur.type is TokenType.KEYWORD:
                hint = f' (reserved word; quote it as "{self.cur.value.lower()}")'
            raise self.error(f"expected {what}, got {self.cur.describe()}{hint}")
        return self.advance().value

    def error(self, message: str, tok: Token | None = None) -> SQLSyntaxError:
        tok = tok or self.cur
        return SQLSyntaxError(message, tok.line, tok.col, self.source)

    def comma_list(self, parse_one: Callable[[], T]) -> tuple[T, ...]:
        items = [parse_one()]
        while self.accept_punct(","):
            items.append(parse_one())
        return tuple(items)

    # -- statements ---------------------------------------------------------------

    def parse_statement(self) -> Select:
        query = self.parse_select()
        self.accept_punct(";")
        if self.cur.type is not TokenType.EOF:
            raise self.error(f"unexpected {self.cur.describe()} after end of statement")
        return query

    def parse_select(self) -> Select:
        self.expect_kw("SELECT")
        distinct = False
        if self.accept_kw("DISTINCT"):
            distinct = True
        else:
            self.accept_kw("ALL")

        items = self.comma_list(self.parse_select_item)

        from_: tuple[Node, ...] = ()
        if self.accept_kw("FROM"):
            from_ = self.comma_list(self.parse_from_item)

        where = self.parse_expr() if self.accept_kw("WHERE") else None

        group_by: tuple[Node, ...] = ()
        if self.accept_kw("GROUP"):
            self.expect_kw("BY")
            group_by = self.comma_list(self.parse_expr)

        having = self.parse_expr() if self.accept_kw("HAVING") else None

        order_by: tuple[OrderItem, ...] = ()
        if self.accept_kw("ORDER"):
            self.expect_kw("BY")
            order_by = self.comma_list(self.parse_order_item)

        limit = offset = None
        if self.accept_kw("LIMIT"):
            limit = self.parse_expr()
            if self.accept_kw("OFFSET"):
                offset = self.parse_expr()
        elif self.accept_kw("OFFSET"):
            offset = self.parse_expr()

        return Select(
            items=items,
            distinct=distinct,
            from_=from_,
            where=where,
            group_by=group_by,
            having=having,
            order_by=order_by,
            limit=limit,
            offset=offset,
        )

    def parse_select_item(self) -> SelectItem:
        if self.at_op("*"):
            self.advance()
            return SelectItem(Star())
        # Lookahead of 3 distinguishes ``t.*`` from the column ``t.x``.
        if (
            self.cur.type is TokenType.IDENT
            and self.peek(1).type is TokenType.PUNCT
            and self.peek(1).value == "."
            and self.peek(2).type is TokenType.OP
            and self.peek(2).value == "*"
        ):
            table = self.advance().value
            self.advance()
            self.advance()
            return SelectItem(Star(table))
        expr = self.parse_expr()
        return SelectItem(expr, self.parse_alias())

    def parse_alias(self) -> str | None:
        """``[AS] ident``. Returns ``None`` if no alias is present."""
        if self.accept_kw("AS"):
            return self.expect_ident("alias after AS")
        if self.cur.type is TokenType.IDENT:
            return self.advance().value
        return None

    def parse_order_item(self) -> OrderItem:
        expr = self.parse_expr()
        desc = False
        if self.accept_kw("DESC"):
            desc = True
        else:
            self.accept_kw("ASC")
        nulls = None
        if self.accept_kw("NULLS"):
            # FIRST/LAST are contextual keywords: identifiers everywhere else.
            if self.cur.type is TokenType.IDENT and self.cur.value.upper() in ("FIRST", "LAST"):
                nulls = self.advance().value.upper()
            else:
                raise self.error(f"expected FIRST or LAST after NULLS, got {self.cur.describe()}")
        return OrderItem(expr, desc, nulls)

    # -- FROM clause --------------------------------------------------------------

    def parse_from_item(self) -> Node:
        left = self.parse_table_primary()
        # Joins are left-associative, so we build a left-deep tree:
        # a JOIN b JOIN c  ==>  Join(Join(a, b), c)
        while True:
            kind_tok = self.cur
            kind = self.parse_join_kind()
            if kind is None:
                return left
            right = self.parse_table_primary()
            on = None
            using: tuple[str, ...] = ()
            if kind != "CROSS":
                if self.accept_kw("ON"):
                    on = self.parse_expr()
                elif self.accept_kw("USING"):
                    self.expect_punct("(")
                    using = self.comma_list(lambda: self.expect_ident("column name in USING"))
                    self.expect_punct(")")
                else:
                    raise self.error(
                        f"expected ON or USING after {kind} JOIN, got {self.cur.describe()}"
                    )
            elif self.at_kw("ON", "USING"):
                raise self.error("CROSS JOIN does not take a join condition", kind_tok)
            left = Join(kind, left, right, on, using)

    def parse_join_kind(self) -> str | None:
        if self.accept_kw("JOIN"):
            return "INNER"
        for kind in ("INNER", "CROSS"):
            if self.accept_kw(kind):
                self.expect_kw("JOIN")
                return kind
        for kind in ("LEFT", "RIGHT", "FULL"):
            if self.accept_kw(kind):
                self.accept_kw("OUTER")
                self.expect_kw("JOIN")
                return kind
        return None

    def parse_table_primary(self) -> Node:
        if self.at_punct("("):
            open_tok = self.advance()
            if not self.at_kw("SELECT"):
                raise self.error("expected SELECT after '(' in FROM clause")
            query = self.parse_select()
            self.expect_punct(")")
            alias = self.parse_alias()
            if alias is None:
                raise self.error("subquery in FROM must have an alias", open_tok)
            return SubqueryRef(query, alias)
        name = self.expect_ident("table name")
        schema = None
        if self.accept_punct("."):
            schema, name = name, self.expect_ident("table name after '.'")
        return TableRef(name, schema, self.parse_alias())

    # -- expressions --------------------------------------------------------------

    def parse_expr(self, min_prec: int = 0) -> Node:
        """Precedence climbing.

        Parse a prefix/primary expression, then repeatedly absorb infix
        operators whose precedence is *strictly greater* than ``min_prec``.
        Parsing the right operand with ``min_prec = prec`` makes every binary
        operator left-associative: ``a - b - c`` is ``(a - b) - c``.
        """
        left = self.parse_prefix()
        while True:
            if PREC_CMP > min_prec:
                predicate = self.parse_predicate_suffix(left)
                if predicate is not None:
                    left = predicate
                    continue
            op = self.binary_operator()
            if op is None:
                break
            prec = BINARY_PRECEDENCE[op]
            if prec <= min_prec:
                break
            self.advance()
            right = self.parse_expr(prec)
            left = Binary(op, left, right)
        return left

    def binary_operator(self) -> str | None:
        tok = self.cur
        if tok.type is TokenType.OP and tok.value in BINARY_PRECEDENCE:
            return tok.value
        if tok.type is TokenType.OP and tok.value == "!=":
            return "<>"  # normalise the two spellings of "not equal"
        if tok.type is TokenType.KEYWORD and tok.value in ("AND", "OR"):
            return tok.value
        return None

    def parse_predicate_suffix(self, left: Node) -> Node | None:
        """Postfix predicates that sit at comparison precedence.

        ``IS [NOT] NULL``, ``[NOT] IN (...)``, ``[NOT] BETWEEN a AND b`` and
        ``[NOT] LIKE p``. Returns ``None`` (consuming nothing) if the current
        token does not start one.
        """
        if self.accept_kw("IS"):
            negated = self.accept_kw("NOT")
            self.expect_kw("NULL")
            return IsNull(left, negated)

        negated = False
        if self.at_kw("NOT") and self.peek().type is TokenType.KEYWORD and self.peek().value in (
            "IN",
            "BETWEEN",
            "LIKE",
        ):
            self.advance()
            negated = True

        if self.accept_kw("IN"):
            self.expect_punct("(")
            if self.at_kw("SELECT"):
                query = self.parse_select()
                self.expect_punct(")")
                return InSubquery(left, query, negated)
            if self.at_punct(")"):
                raise self.error("IN list cannot be empty")
            items = self.comma_list(self.parse_expr)
            self.expect_punct(")")
            return InList(left, items, negated)

        if self.accept_kw("BETWEEN"):
            # Bounds bind tighter than AND, so the AND here is BETWEEN's own.
            low = self.parse_expr(PREC_CMP)
            self.expect_kw("AND")
            high = self.parse_expr(PREC_CMP)
            return Between(left, low, high, negated)

        if self.accept_kw("LIKE"):
            return Like(left, self.parse_expr(PREC_CMP), negated)

        return None

    def parse_prefix(self) -> Node:
        if self.accept_kw("NOT"):
            return Unary("NOT", self.parse_expr(PREC_NOT))
        if self.at_op("-", "+"):
            op = self.advance().value
            return Unary(op, self.parse_expr(PREC_UNARY))
        return self.parse_primary()

    def parse_primary(self) -> Node:
        tok = self.cur
        if tok.type is TokenType.NUMBER:
            self.advance()
            text = tok.value
            value: int | float = float(text) if any(c in text for c in ".eE") else int(text)
            return Literal(value, "number")
        if tok.type is TokenType.STRING:
            self.advance()
            return Literal(tok.value, "string")
        if self.accept_kw("NULL"):
            return Literal(None, "null")
        if self.accept_kw("TRUE"):
            return Literal(True, "bool")
        if self.accept_kw("FALSE"):
            return Literal(False, "bool")
        if self.at_kw("CASE"):
            return self.parse_case()
        if self.accept_kw("EXISTS"):
            self.expect_punct("(")
            query = self.parse_select()
            self.expect_punct(")")
            return Exists(query)
        if self.accept_punct("("):
            if self.at_kw("SELECT"):
                query = self.parse_select()
                self.expect_punct(")")
                return ScalarSubquery(query)
            # Grouping parentheses leave no trace in the AST: the tree shape
            # already encodes the grouping.
            inner = self.parse_expr()
            self.expect_punct(")")
            return inner
        if tok.type is TokenType.IDENT:
            return self.parse_identifier_expr()
        if tok.type is TokenType.OP and tok.value == "*":
            raise self.error("'*' is only allowed in a select list or COUNT(*)")
        raise self.error(f"expected expression, got {tok.describe()}")

    def parse_identifier_expr(self) -> Node:
        name = self.advance().value
        if self.at_punct("("):
            return self.parse_function_call(name)
        if self.accept_punct("."):
            if self.at_op("*"):
                raise self.error(f"'{name}.*' is only allowed in a select list")
            return Column(self.expect_ident("column name after '.'"), table=name)
        return Column(name)

    def parse_function_call(self, name: str) -> FuncCall:
        self.expect_punct("(")
        if self.at_op("*"):
            self.advance()
            self.expect_punct(")")
            return FuncCall(name, star=True)
        distinct = self.accept_kw("DISTINCT")
        args: tuple[Node, ...] = ()
        if not self.at_punct(")"):
            args = self.comma_list(self.parse_expr)
        elif distinct:
            raise self.error("DISTINCT requires an argument")
        self.expect_punct(")")
        return FuncCall(name, args, distinct)

    def parse_case(self) -> Case:
        self.expect_kw("CASE")
        if self.at_kw("END"):
            raise self.error("CASE requires at least one WHEN")
        operand = None if self.at_kw("WHEN") else self.parse_expr()
        whens = []
        while self.accept_kw("WHEN"):
            condition = self.parse_expr()
            self.expect_kw("THEN")
            whens.append(WhenClause(condition, self.parse_expr()))
        if not whens:
            raise self.error("CASE requires at least one WHEN")
        else_ = self.parse_expr() if self.accept_kw("ELSE") else None
        self.expect_kw("END")
        return Case(operand, tuple(whens), else_)


def parse(sql: str) -> Select:
    """Parse one SELECT statement (optionally ending in ``;``) into an AST."""
    return Parser(sql).parse_statement()


def parse_expression(sql: str) -> Node:
    """Parse a standalone expression such as ``a + 1 > b``."""
    parser = Parser(sql)
    expr = parser.parse_expr()
    if parser.cur.type is not TokenType.EOF:
        raise parser.error(f"unexpected {parser.cur.describe()} after expression")
    return expr
