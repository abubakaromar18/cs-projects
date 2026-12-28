# 138 · Packet Sniffer

An educational, passive packet sniffer in Python. **scapy** handles the
plumbing (opening a raw socket, reading/writing pcap files, crafting test
traffic), while every protocol header — Ethernet, 802.1Q, ARP, IPv4, IPv6,
TCP, UDP, ICMP/ICMPv6 — is **decoded by hand from raw bytes** with `struct`,
so the wire format of each protocol is right there in the source. scapy's own
dissectors are only used as a reference oracle in the tests.

On top of the decoder sit a tcpdump-style display-filter language, a
bidirectional flow table with a passive TCP state tracker, and tcpdump- and
Wireshark-like output.

> **Use responsibly.** Only capture on interfaces and networks you own or are
> authorised to monitor. The tool never transmits a packet; the built-in demo
> uses synthetic traffic between private addresses, so you can explore
> everything without privileges or a network.

## Features

- Live capture from a local interface (`pktsniff live`), or offline decoding
  of pcap/pcapng files (`pktsniff read`), plus a synthetic `demo` capture.
- Hand-written decoders with field-level validation and checksum verification:
  IPv4 header checksum, TCP/UDP/ICMPv6 checksums over the IPv4/IPv6
  pseudo-header, ICMP checksum.
- TCP option parsing (MSS, window scale, SACK-permitted, SACK blocks,
  timestamps), 802.1Q VLAN tags, IPv4 fragments, Ethernet padding.
- Never crashes on bad input: truncated or malformed frames keep the layers
  that decoded and report the error.
- Display filters: `tcp port 80`, `src host 10.0.0.1 and not icmp`,
  `net 192.168.0.0/16`, `flags syn,ack`, `len > 100`, `(udp or arp) && !port 53`.
- Flow statistics: packets/bytes per conversation, protocol histogram,
  bad-checksum count, TCP state (`SYN_SENT`, `ESTABLISHED`, `CLOSED`, `RESET`…).
- Save matching packets back to pcap (`-w`), verbose header trees (`-v`),
  hex dumps (`-x`).

## CS concepts demonstrated

| Concept | Where |
|---|---|
| Protocol layering and demultiplexing (EtherType → IP proto → transport) | `decoder.decode`, `_decode_ip` |
| Binary parsing, network byte order, bit fields (IHL, flags, DSCP/ECN, flow label) | `decoder.py` |
| One's-complement arithmetic, end-around carry, RFC 1071 Internet checksum | `checksum.py` |
| Pseudo-headers: why TCP/UDP checksums cover IP addresses | `checksum.ipv4_pseudo_header` / `ipv6_pseudo_header` |
| TLV encoding (TCP options) and defensive parsing of untrusted input | `_parse_tcp_options`, `DecodeError` handling |
| Tokenizer + recursive-descent parser with operator precedence, compiled to closures | `filters.py` |
| Hashing with canonical keys (direction-independent 5-tuple) | `flows.FlowKey` |
| Finite-state machine (passive TCP connection tracking) | `flows.Flow._tcp_transition` |
| Streaming I/O over a file format (pcap) | `capture.read_pcap` |

## Project layout

```
src/pktsniff/
  checksum.py   Internet checksum + pseudo-headers
  decoder.py    Ethernet/ARP/IPv4/IPv6/TCP/UDP/ICMP decoders and the dispatcher
  filters.py    display-filter tokenizer, parser and compiler
  flows.py      flow table, TCP state tracking, statistics report
  formatter.py  tcpdump-style summaries, layer trees, hex dumps
  capture.py    scapy-backed live capture, pcap I/O, synthetic demo traffic
  cli.py        argparse front end
tests/          pytest suite (decoders vs. scapy, filters, flows, CLI, live loopback)
```

## Build, run, test

Requires Python 3.10+.

```bash
make install        # pip install -e '.[dev]'  (pulls in scapy + pytest)
make test           # python -m pytest
make demo           # synthesise demo.pcap and decode it with --stats
```

Without installing, use `PYTHONPATH=src python3 -m pktsniff ...`.

```bash
pktsniff demo --stats                         # no privileges needed
pktsniff demo --out lab.pcap                  # write the synthetic capture
pktsniff read lab.pcap -f "tcp port 80" -v    # header-by-header view
pktsniff read lab.pcap -f "flags syn" -x      # with hex dump
sudo pktsniff live -i lo -c 20 -f "tcp"       # live, on your own loopback
sudo pktsniff live -i eth0 -t 10 --stats -w capture.pcap
```

Live capture needs root or `CAP_NET_RAW`. The test-suite includes a live test
that opens a TCP connection to itself on `lo` and checks it was captured; it
is skipped automatically when not running as root.

## Example output

```
$ pktsniff demo --stats
22:13:20.000000 ARP, Request who-has 192.168.56.20 tell 192.168.56.10, length 42
22:13:20.025000 IP 192.168.56.10 > 192.168.56.20: ICMP echo-request, id 4660, seq 1, length 20
22:13:20.075000 IP 192.168.56.10.40000 > 192.168.56.20.80: Flags [S], seq 1000, win 64240, options [MSS 1460,SAckOK,Timestamp (1, 0),WScale 7], length 0
22:13:20.087500 IP 192.168.56.20.80 > 192.168.56.10.40000: Flags [S.], seq 5000, ack 1001, win 65160, options [...], length 0
22:13:20.112500 IP 192.168.56.10.40000 > 192.168.56.20.80: Flags [P.], seq 1001:1049, ack 5001, win 502, length 48
...
22:13:20.212500 IP6 fd00::10.5000 > fd00::20.5001: UDP, length 8
22:13:20.225000 IP 192.168.56.10.40002 > 192.168.56.20.22: Flags [S], seq 1, win 8192, length 0 [bad cksum]

19 packets, 1213 bytes, 6 flows
decode errors: 0, bad checksums: 1
protocols: Ethernet=19, IPv4=16, TCP=12, UDP=3, ARP=2, ICMP=2, IPv6=1

flow                                                  pkts   bytes  dur(s)  state
TCP 192.168.56.10:40000 <-> 192.168.56.20:80             9     617   0.100  CLOSED
UDP 192.168.56.1:53 <-> 192.168.56.10:53000              2     172   0.013  -
ICMP 192.168.56.10:4660 <-> 192.168.56.20:4660           2     108   0.012  -
TCP 192.168.56.10:40001 <-> 192.168.56.20:8443           2     108   0.013  RESET
UDP [fd00::10]:5000 <-> [fd00::20]:5001                  1      70   0.000  -
TCP 192.168.56.10:40002 <-> 192.168.56.20:22             1      54   0.000  SYN_SENT
```

Verbose mode (`-v`) shows every field:

```
  IPv4
    ihl      5 (20 bytes)
    len      60
    flags    DF
    ttl      64
    proto    TCP
    cksum    0x4939 (ok)
  TCP
    off      10 (40 bytes)
    flags    SYN
    cksum    0xbb26 (ok)
    options  [('MSS', 1460), ('SAckOK', None), ('Timestamp', (1, 0)), ('NOP', None), ('WScale', 7)]
```

## Notes and limitations

- Filters run in user space on decoded packets (no kernel BPF), so every frame
  is copied up from the kernel. That's fine for learning and light captures.
- IPv6 extension headers are not walked; IPv4 fragments are not reassembled.
- TCP checksums on locally generated traffic may show as bad when the NIC (or
  loopback) uses checksum offload — the kernel fills them in later.

## Possible extensions

- Compile the filter language to classic BPF bytecode and attach it with
  `SO_ATTACH_FILTER`, comparing throughput with the user-space filter.
- IPv4 fragment reassembly and TCP stream reassembly (follow-stream view).
- Application-layer decoders: DNS, HTTP/1.1 request lines, TLS ClientHello SNI.
- Walk IPv6 extension headers (hop-by-hop, routing, fragment).
- A curses live view with per-flow throughput, or export flows as JSON / NetFlow.
