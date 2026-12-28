import io
import os
import socket
import threading

import pytest
from scapy.layers.inet import IP, TCP
from scapy.layers.l2 import Ether
from scapy.utils import wrpcap

from pktsniff import capture, decode, formatter
from pktsniff.cli import main
from pktsniff.flows import CLOSED, ESTABLISHED, MIDSTREAM, RESET, SYN_SENT, FlowKey, FlowTable


@pytest.fixture(scope="module")
def demo():
    return [decode(bytes(f), float(f.time)) for f in capture.demo_packets()]


def _tcp(src, sport, dst, dport, flags):
    return decode(bytes(Ether() / IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags=flags)))


# -- flows ----------------------------------------------------------------------

def test_flow_key_is_direction_independent():
    a = _tcp("10.0.0.1", 1111, "10.0.0.2", 80, "S")
    b = _tcp("10.0.0.2", 80, "10.0.0.1", 1111, "SA")
    (ka, fa), (kb, fb) = FlowKey.from_packet(a), FlowKey.from_packet(b)
    assert ka == kb and fa != fb


def test_tcp_state_machine():
    t = FlowTable()
    c, s = ("10.0.0.1", 1111), ("10.0.0.2", 80)
    seq = [(c, s, "S", SYN_SENT), (s, c, "SA", "SYN_RCVD"), (c, s, "A", ESTABLISHED),
           (c, s, "PA", ESTABLISHED), (c, s, "FA", "FIN_WAIT"), (s, c, "FA", CLOSED)]
    for (src, sp), (dst, dp), flags, want in seq:
        flow = t.add(_tcp(src, sp, dst, dp, flags))
        assert flow.state == want, flags
    assert len(t.flows) == 1 and flow.packets_ab == 4 and flow.packets_ba == 2


def test_tcp_reset_and_midstream():
    t = FlowTable()
    t.add(_tcp("10.0.0.1", 1, "10.0.0.2", 2, "S"))
    assert t.add(_tcp("10.0.0.2", 2, "10.0.0.1", 1, "RA")).state == RESET
    assert t.add(_tcp("10.0.0.3", 3, "10.0.0.4", 4, "A")).state == MIDSTREAM


def test_demo_statistics(demo):
    t = FlowTable().extend(demo)
    assert t.total_packets == len(demo) == 19
    assert t.bad_checksums == 1 and t.decode_errors == 0
    assert t.protocols["ARP"] == 2 and t.protocols["IPv6"] == 1
    http = next(f for f in t.flows.values() if f.key.b[1] == 80 or f.key.a[1] == 80)
    assert http.state == CLOSED and http.packets == 9
    assert t.top(1)[0] is http
    report = t.report()
    assert "19 packets" in report and "bad checksums: 1" in report


# -- formatter ------------------------------------------------------------------

def test_summary_lines(demo):
    lines = [formatter.summary(p) for p in demo]
    assert "ARP, Request who-has 192.168.56.20 tell 192.168.56.10" in lines[0]
    assert "ICMP echo-request, id 4660, seq 1" in lines[2]
    assert "Flags [S], seq 1000" in lines[6] and "MSS 1460" in lines[6]
    assert "Flags [S.], seq 5000, ack 1001" in lines[7]
    assert "seq 1001:1049" in lines[9] and "length 48" in lines[9]
    assert "IP6 fd00::10.5000 > fd00::20.5001: UDP" in lines[17]
    assert lines[18].endswith("[bad cksum]")


def test_detail_and_hexdump(demo):
    text = formatter.detail(demo[9], with_hex=True)
    assert "GET /index.html" in text
    assert "cksum    0x" in text and "(ok)" in text
    assert "\n0000  " in text
    dump = formatter.hexdump(b"ABC\x00")
    assert dump == "0000  41 42 43 00" + " " * (47 - 11) + "  ABC."


# -- pcap I/O and CLI -------------------------------------------------------------

def test_pcap_round_trip(tmp_path, demo):
    path = tmp_path / "demo.pcap"
    wrpcap(str(path), capture.demo_packets())
    back = list(capture.read_pcap(str(path)))
    assert [p.raw for p in back] == [p.raw for p in demo]
    assert back[0].timestamp == pytest.approx(demo[0].timestamp)

    out = tmp_path / "copy.pcap"
    capture.write_pcap(str(out), back[:3])
    assert [p.raw for p in capture.read_pcap(str(out))] == [p.raw for p in demo[:3]]


def test_cli_read_with_filter_and_write(tmp_path):
    src, dst = tmp_path / "in.pcap", tmp_path / "out.pcap"
    wrpcap(str(src), capture.demo_packets())
    buf = io.StringIO()
    rc = main(["read", str(src), "-f", "tcp port 80", "--stats", "-w", str(dst)], out=buf)
    assert rc == 0
    text = buf.getvalue()
    assert "9 packets" in text and "1 flows" in text
    assert "ARP" not in text.split("\n\n")[0]
    assert len(list(capture.read_pcap(str(dst)))) == 9


def test_cli_demo_verbose():
    buf = io.StringIO()
    assert main(["demo", "-v", "-f", "arp"], out=buf) == 0
    assert buf.getvalue().count("  ARP") == 2


def test_cli_bad_filter(capsys):
    assert main(["demo", "-f", "port"]) == 2
    assert "bad filter" in capsys.readouterr().err


def test_cli_missing_file(capsys):
    assert main(["read", "/nonexistent/x.pcap"]) == 1


# -- live capture (only where we have privileges) ---------------------------------

@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() != 0,
                    reason="live capture requires root/CAP_NET_RAW")
def test_live_capture_on_loopback():
    """Generate local TCP traffic to ourselves and sniff it on `lo`."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def chatter():
        import time
        time.sleep(0.5)  # give the sniffer time to open its socket
        with socket.create_connection(("127.0.0.1", port)) as c:
            conn, _ = srv.accept()
            c.sendall(b"hello sniffer")
            conn.recv(100)
            conn.close()

    th = threading.Thread(target=chatter)
    th.start()
    got = []
    try:
        capture.live("lo", got.append, timeout=3)
    except (PermissionError, OSError) as exc:
        th.join()
        pytest.skip(f"cannot open raw socket here: {exc}")
    th.join()
    srv.close()
    from pktsniff.decoder import TCP as DTCP
    ours = [p for p in got if (t := p.get(DTCP)) and port in (t.sport, t.dport)]
    assert ours, "expected to capture our own loopback connection"
    assert any(p.payload == b"hello sniffer" for p in ours)
    # Note: TCP checksums on loopback are often left to (non-existent)
    # offload hardware, so they are not asserted here.
