"""A tiny BPF-flavoured display-filter language.

Real sniffers push filters into the kernel as BPF bytecode. Here the filter
is applied in user space to *decoded* packets, which keeps it portable and
lets it be tested without privileges. The grammar is a classic
recursive-descent one with the usual precedence (``not`` > ``and`` > ``or``):

    expr    := and_e ( "or" and_e )*
    and_e   := not_e ( "and" not_e )*
    not_e   := "not" not_e | primary
    primary := "(" expr ")" | proto [qualifier] | qualifier | "len" CMP INT
    proto   := "eth" | "arp" | "ip" | "ip6" | "tcp" | "udp" | "icmp"
    qualifier := [dir] "port" INT | [dir] "host" ADDR | [dir] "net" CIDR
               | "flags" FLAG ("," FLAG)*
    dir     := "src" | "dst"
    CMP     := "<" | "<=" | ">" | ">=" | "==" | "!="

``&&``, ``||`` and ``!`` are accepted as synonyms. A protocol followed by a
qualifier (``tcp port 80``) means ``tcp and port 80``, as in tcpdump.

The parser compiles the expression straight into nested Python closures, so
evaluating a filter is just a function call per packet.
"""

from __future__ import annotations

import ipaddress
import operator
import re
from typing import Callable

from .decoder import ARP, ICMP, TCP, UDP, Ethernet, IPv4, IPv6, Packet

Predicate = Callable[[Packet], bool]


class FilterError(ValueError):
    """Raised for a syntax error in a filter expression."""


_TOKEN_RE = re.compile(r"\s*(<=|>=|==|!=|&&|\|\||[()<>!,]|[^\s()<>!=,&|]+)")

_SYNONYMS = {"&&": "and", "||": "or", "!": "not"}

_PROTOCOLS: dict[str, Predicate] = {
    "eth": lambda p: Ethernet in p,
    "arp": lambda p: ARP in p,
    "ip": lambda p: IPv4 in p,
    "ip6": lambda p: IPv6 in p,
    "tcp": lambda p: TCP in p,
    "udp": lambda p: UDP in p,
    "icmp": lambda p: ICMP in p,
}

_CMP = {"<": operator.lt, "<=": operator.le, ">": operator.gt,
        ">=": operator.ge, "==": operator.eq, "!=": operator.ne}


def tokenize(text: str) -> list[str]:
    tokens, pos = [], 0
    text = text.strip()
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if not m or m.end() == pos:
            raise FilterError(f"unexpected character at {pos}: {text[pos:]!r}")
        tok = m.group(1)
        tokens.append(_SYNONYMS.get(tok, tok.lower() if tok.isalpha() else tok))
        pos = m.end()
    return tokens


# -- helpers that look inside a packet ---------------------------------------

def _ports(p: Packet, direction: str | None) -> list[int]:
    t = p.get(TCP) or p.get(UDP)
    if t is None:
        return []
    if direction == "src":
        return [t.sport]
    if direction == "dst":
        return [t.dport]
    return [t.sport, t.dport]


def _addrs(p: Packet, direction: str | None) -> list[str]:
    ip = p.ip
    if ip is not None:
        src, dst = ip.src, ip.dst
    elif (arp := p.get(ARP)) is not None:
        src, dst = arp.sender_ip, arp.target_ip
    else:
        return []
    return {"src": [src], "dst": [dst]}.get(direction, [src, dst])


class _Parser:
    def __init__(self, tokens: list[str]):
        self.toks = tokens
        self.i = 0

    # token stream primitives
    def peek(self) -> str | None:
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self) -> str:
        tok = self.peek()
        if tok is None:
            raise FilterError("unexpected end of filter")
        self.i += 1
        return tok

    def expect(self, tok: str) -> None:
        got = self.take()
        if got != tok:
            raise FilterError(f"expected {tok!r}, got {got!r}")

    # grammar rules
    def parse(self) -> Predicate:
        if not self.toks:
            return lambda p: True
        pred = self.expr()
        if self.peek() is not None:
            raise FilterError(f"unexpected token {self.peek()!r}")
        return pred

    def expr(self) -> Predicate:
        terms = [self.and_e()]
        while self.peek() == "or":
            self.take()
            terms.append(self.and_e())
        return terms[0] if len(terms) == 1 else (lambda p: any(t(p) for t in terms))

    def and_e(self) -> Predicate:
        terms = [self.not_e()]
        while self.peek() == "and":
            self.take()
            terms.append(self.not_e())
        return terms[0] if len(terms) == 1 else (lambda p: all(t(p) for t in terms))

    def not_e(self) -> Predicate:
        if self.peek() == "not":
            self.take()
            inner = self.not_e()
            return lambda p: not inner(p)
        return self.primary()

    def primary(self) -> Predicate:
        tok = self.peek()
        if tok == "(":
            self.take()
            inner = self.expr()
            self.expect(")")
            return inner
        if tok in _PROTOCOLS:
            self.take()
            proto = _PROTOCOLS[tok]
            if self._starts_qualifier():
                qual = self.qualifier()
                return lambda p: proto(p) and qual(p)
            return proto
        if tok == "len":
            self.take()
            op = self.take()
            if op not in _CMP:
                raise FilterError(f"expected comparison after 'len', got {op!r}")
            n = self._int(self.take())
            cmp = _CMP[op]
            return lambda p: cmp(p.length, n)
        if self._starts_qualifier():
            return self.qualifier()
        raise FilterError(f"unexpected token {tok!r}" if tok else "unexpected end of filter")

    def _starts_qualifier(self) -> bool:
        return self.peek() in ("src", "dst", "port", "host", "net", "flags")

    def qualifier(self) -> Predicate:
        direction = None
        if self.peek() in ("src", "dst"):
            direction = self.take()
        kind = self.take()
        if kind == "port":
            n = self._int(self.take())
            if not 0 <= n <= 65535:
                raise FilterError(f"port out of range: {n}")
            return lambda p: n in _ports(p, direction)
        if kind == "host":
            addr = self._addr(self.take())
            return lambda p: addr in _addrs(p, direction)
        if kind == "net":
            raw = self.take()
            try:
                net = ipaddress.ip_network(raw, strict=False)
            except ValueError as exc:
                raise FilterError(f"bad network {raw!r}") from exc
            return lambda p: any(ipaddress.ip_address(a) in net for a in _addrs(p, direction))
        if kind == "flags" and direction is None:
            wanted = [self.take().upper()]
            while self.peek() == ",":
                self.take()
                wanted.append(self.take().upper())
            valid = {"SYN", "ACK", "FIN", "RST", "PSH", "URG", "ECE", "CWR"}
            if bad := [w for w in wanted if w not in valid]:
                raise FilterError(f"unknown TCP flag(s): {', '.join(bad)}")
            return lambda p: (t := p.get(TCP)) is not None and all(t.has(f) for f in wanted)
        raise FilterError(f"expected port/host/net after {direction!r}" if direction
                          else f"unexpected token {kind!r}")

    @staticmethod
    def _int(tok: str) -> int:
        try:
            return int(tok, 0)
        except ValueError as exc:
            raise FilterError(f"expected integer, got {tok!r}") from exc

    @staticmethod
    def _addr(tok: str) -> str:
        try:
            # Normalise so "::1" and "0:0::1" compare equal.
            return str(ipaddress.ip_address(tok))
        except ValueError as exc:
            raise FilterError(f"bad IP address {tok!r}") from exc


def compile_filter(text: str | None) -> Predicate:
    """Compile a filter string into a predicate; empty/None matches all."""
    return _Parser(tokenize(text or "")).parse()
