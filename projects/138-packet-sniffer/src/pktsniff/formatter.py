"""Human-readable output: tcpdump-style one-liners, layer trees, hex dumps."""

from __future__ import annotations

import datetime as _dt

from .decoder import (ARP, ICMP, IP_PROTO_NAMES, TCP, UDP, Ethernet, IPv4, IPv6,
                      Packet)


def _ts(t: float) -> str:
    return _dt.datetime.fromtimestamp(t, _dt.timezone.utc).strftime("%H:%M:%S.%f")


def _host(addr: str, port: int | None = None) -> str:
    return addr if port is None else f"{addr}.{port}"


def _ck(ok: bool | None) -> str:
    return {True: "", False: " [bad cksum]", None: ""}[ok]


def summary(pkt: Packet) -> str:
    """One line per packet, modelled on ``tcpdump -n`` output."""
    head = _ts(pkt.timestamp)
    if pkt.error and not pkt.layers:
        return f"{head} [undecodable: {pkt.error}] length {pkt.length}"

    arp = pkt.get(ARP)
    if arp is not None:
        if arp.op == 1:
            body = f"ARP, Request who-has {arp.target_ip} tell {arp.sender_ip}"
        elif arp.op == 2:
            body = f"ARP, Reply {arp.sender_ip} is-at {arp.sender_mac}"
        else:
            body = f"ARP, {arp.op_name}"
        return f"{head} {body}, length {pkt.length}"

    ip = pkt.ip
    if ip is None:
        eth = pkt.get(Ethernet)
        et = f"ethertype 0x{eth.ethertype:04x}" if eth else "unknown"
        return f"{head} {et}, length {pkt.length}"

    fam = "IP" if isinstance(ip, IPv4) else "IP6"
    ip_bad = " [bad ip cksum]" if isinstance(ip, IPv4) and not ip.checksum_ok else ""
    t = pkt.transport
    if isinstance(t, TCP):
        parts = [f"Flags [{t.flag_str}]"]
        if t.has("SYN") or t.has("FIN") or pkt.payload:
            end = t.seq + len(pkt.payload)
            parts.append(f"seq {t.seq}" if end == t.seq else f"seq {t.seq}:{end}")
        if t.has("ACK"):
            parts.append(f"ack {t.ack}")
        parts.append(f"win {t.window}")
        opts = [n if v is None else f"{n} {v}" for n, v in t.options if n not in ("NOP", "EOL")]
        if opts:
            parts.append(f"options [{','.join(opts)}]")
        parts.append(f"length {len(pkt.payload)}")
        body = (f"{_host(ip.src, t.sport)} > {_host(ip.dst, t.dport)}: "
                + ", ".join(parts) + _ck(t.checksum_ok))
    elif isinstance(t, UDP):
        body = (f"{_host(ip.src, t.sport)} > {_host(ip.dst, t.dport)}: "
                f"UDP, length {len(t.payload)}{_ck(t.checksum_ok)}")
    elif isinstance(t, ICMP):
        extra = ""
        if (idseq := t.echo_id_seq) is not None:
            extra = f", id {idseq[0]}, seq {idseq[1]}"
        body = (f"{ip.src} > {ip.dst}: {t.name} {t.type_name}{extra}, "
                f"length {len(t.payload) + 8}{_ck(t.checksum_ok)}")
    else:
        proto = IP_PROTO_NAMES.get(ip.proto, str(ip.proto))
        frag = ""
        if isinstance(ip, IPv4) and ip.is_fragment:
            frag = f" (frag {ip.ident}:{len(pkt.payload)}@{ip.frag_offset}{'+' if ip.more_fragments else ''})"
        body = f"{ip.src} > {ip.dst}: {proto}{frag}, length {len(pkt.payload)}"
    err = f" [truncated: {pkt.error}]" if pkt.error else ""
    return f"{head} {fam} {body}{ip_bad}{err}"


def _fields(layer) -> list[tuple[str, object]]:
    """Fields worth showing for each layer, in wire order."""
    if isinstance(layer, Ethernet):
        out = [("dst", layer.dst), ("src", layer.src), ("type", f"0x{layer.ethertype:04x}")]
        if layer.vlan is not None:
            out.append(("vlan", layer.vlan))
        return out
    if isinstance(layer, ARP):
        return [("op", layer.op_name), ("sender", f"{layer.sender_mac} {layer.sender_ip}"),
                ("target", f"{layer.target_mac} {layer.target_ip}")]
    if isinstance(layer, IPv4):
        flags = "".join(f for f, on in (("DF", layer.dont_fragment), ("MF", layer.more_fragments)) if on)
        return [("ihl", f"{layer.ihl} ({layer.ihl * 4} bytes)"), ("dscp", layer.dscp),
                ("ecn", layer.ecn), ("len", layer.total_length), ("id", layer.ident),
                ("flags", flags or "-"), ("frag", layer.frag_offset), ("ttl", layer.ttl),
                ("proto", IP_PROTO_NAMES.get(layer.proto, layer.proto)),
                ("cksum", f"0x{layer.checksum:04x} ({'ok' if layer.checksum_ok else 'BAD'})"),
                ("src", layer.src), ("dst", layer.dst)]
    if isinstance(layer, IPv6):
        return [("tc", layer.traffic_class), ("flow", f"0x{layer.flow_label:05x}"),
                ("plen", layer.payload_length),
                ("nh", IP_PROTO_NAMES.get(layer.next_header, layer.next_header)),
                ("hlim", layer.hop_limit), ("src", layer.src), ("dst", layer.dst)]

    def ck(ok):
        return "unchecked" if ok is None else ("ok" if ok else "BAD")

    if isinstance(layer, TCP):
        return [("sport", layer.sport), ("dport", layer.dport), ("seq", layer.seq),
                ("ack", layer.ack), ("off", f"{layer.data_offset} ({layer.data_offset * 4} bytes)"),
                ("flags", " ".join(layer.flag_names) or "-"), ("win", layer.window),
                ("cksum", f"0x{layer.checksum:04x} ({ck(layer.checksum_ok)})"),
                ("urg", layer.urgent), ("options", list(layer.options) or "-")]
    if isinstance(layer, UDP):
        return [("sport", layer.sport), ("dport", layer.dport), ("len", layer.length),
                ("cksum", f"0x{layer.checksum:04x} ({ck(layer.checksum_ok)})")]
    if isinstance(layer, ICMP):
        return [("type", f"{layer.type} ({layer.type_name})"), ("code", layer.code),
                ("cksum", f"0x{layer.checksum:04x} ({ck(layer.checksum_ok)})")]
    return []


def hexdump(data: bytes, width: int = 16) -> str:
    """Classic offset / hex / ASCII dump."""
    lines = []
    for off in range(0, len(data), width):
        chunk = data[off:off + width]
        hexpart = " ".join(f"{b:02x}" for b in chunk)
        text = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in chunk)
        lines.append(f"{off:04x}  {hexpart:<{width * 3 - 1}}  {text}")
    return "\n".join(lines)


def detail(pkt: Packet, with_hex: bool = False) -> str:
    """Multi-line, layer-by-layer view (like Wireshark's packet tree)."""
    lines = [summary(pkt)]
    for layer in pkt.layers:
        lines.append(f"  {layer.name}")
        for name, value in _fields(layer):
            lines.append(f"    {name:<8} {value}")
    if pkt.payload:
        preview = pkt.payload[:48]
        text = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in preview)
        more = "..." if len(pkt.payload) > 48 else ""
        lines.append(f"  Payload ({len(pkt.payload)} bytes): {text}{more}")
    if pkt.error:
        lines.append(f"  ! {pkt.error}")
    if with_hex:
        lines.append(hexdump(pkt.raw))
    return "\n".join(lines)
