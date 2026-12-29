"""sqlast: a from-scratch SQL SELECT parser producing a typed AST."""

from .analysis import check, referenced_columns, referenced_tables, subquery_depth
from .errors import SQLSyntaxError
from .formatter import format_tree, to_sql
from .lexer import Token, TokenType, tokenize
from .nodes import to_dict, walk
from .parser import parse, parse_expression

__all__ = [
    "SQLSyntaxError",
    "Token",
    "TokenType",
    "check",
    "format_tree",
    "parse",
    "parse_expression",
    "referenced_columns",
    "referenced_tables",
    "subquery_depth",
    "to_dict",
    "to_sql",
    "tokenize",
    "walk",
]

__version__ = "1.0.0"
