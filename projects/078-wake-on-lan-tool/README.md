# 078 · Wake-on-LAN Tool

A dependency-free Python CLI that builds, sends and inspects Wake-on-LAN
"magic packets", keeps a small address book of your machines, and includes a
listener so you can verify packets arrive before blaming your BIOS.

```
$ wol hosts add nas aa-bb-cc-dd-ee-ff --address 192.168.1.255
saved nas -> aa:bb:cc:dd:ee:ff
$ wol send nas
sent 3 magic packet(s) to aa:bb:cc:dd:ee:ff (nas) via 192.168.1.255:9 [306 bytes]
```

> Use it to wake machines on networks you own or administer. It only sends
> the standard wake payload; it does not scan or probe anything.

## Features

- Accepts MACs as `aa:bb:..`, `aa-bb-..`, `aabb.ccdd.eeff` (Cisco) or bare hex
- Limited broadcast (`255.255.255.255`), any directed broadcast, or `--network 192.168.1.0/24` to compute it for you
- SecureOn passwords (6-byte or 4-byte dotted-quad)
- Sends several copies (UDP has no delivery guarantee and a sleeping host can't ACK)
- `wol packet` prints a hex dump of the exact payload without sending it
- `wol listen` decodes incoming packets, including ones embedded in larger datagrams
- Saved hosts in `~/.config/wol/hosts.json` (honours `XDG_CONFIG_HOME`), written atomically

## CS concepts

| Concept | Where |
|---|---|
| **Link-layer addressing** – EUI-48 structure, multicast & locally-administered bits | `mac.py` |
| **Binary protocol framing** – 6×`FF` sync stream + 16×MAC + optional password | `packet.py` |
| **Pattern matching like hardware** – a NIC scans the frame for the pattern instead of parsing headers; `find_magic_packet` mimics that | `packet.py` |
| **Broadcast vs unicast, limited vs directed broadcast**, subnet math with CIDR | `sender.py` |
| **Socket options** – `SO_BROADCAST`, `SO_REUSEADDR`, binding to pick an interface | `sender.py`, `listener.py` |
| **Unreliable transport** – redundancy instead of acknowledgement | `sender.py` |
| **Dependency injection** for testable I/O (fake socket factory) | `sender.py`, tests |
| **Atomic file writes** (temp file + `os.replace`) | `hosts.py` |

### Packet layout

```
offset  0      6                                              102   108
        +------+-----------------------------------------------+-----+
        | FF×6 | MAC MAC MAC MAC MAC MAC MAC MAC ... (16 times) | pw? |
        +------+-----------------------------------------------+-----+
```

Why it works on a sleeping machine: the NIC stays in a low-power state with
just enough logic to compare incoming frames against this pattern for its own
MAC. No IP stack is running, which is why the packet is broadcast rather than
sent to the host's IP (the switch may not even know which port it's on).

## Build, run, test

Requires Python 3.10+. No runtime dependencies.

```bash
make install            # pip install -e ".[dev]"
make test               # 52 pytest tests
make demo               # hex dump + send to a localhost listener (no LAN traffic)

# Or without installing:
PYTHONPATH=src python -m wol --help
```

The tests use a fake socket for broadcast behaviour and a real UDP socket on
`127.0.0.1` (random port) for an end-to-end round trip, so they never put
packets on your network.

## Usage

```bash
wol send aa:bb:cc:dd:ee:ff                     # 3 packets to 255.255.255.255:9
wol send aa:bb:cc:dd:ee:ff -n 10.0.4.0/22      # directed broadcast 10.0.7.255
wol send nas pc -c 5 -p 7                      # several saved hosts, port 7
wol send aa:bb:cc:dd:ee:ff --password 01:02:03:04:05:06
wol packet aabbccddeeff                        # show bytes, send nothing
wol hosts ls
wol hosts rm nas
wol listen --host 0.0.0.0 --port 9999          # watch what arrives on your LAN
```

Example listener output:

```
listening on 127.0.0.1:40009 (Ctrl+C to stop)
127.0.0.1:36615: magic packet for aa:bb:cc:dd:ee:ff
```

### Troubleshooting

- Enable WoL in BIOS/UEFI *and* the OS NIC driver (`ethtool -s eth0 wol g` on Linux).
- Most Wi-Fi adapters can't wake from sleep; use Ethernet.
- Across subnets you need a router that forwards directed broadcasts or a relay on the target subnet.
- Listening on port 9 or 7 may need elevated privileges; pick a high port for testing.

## Possible extensions

- Raw Ethernet frames (EtherType `0x0842`) via `AF_PACKET` for networks without IP broadcast
- Auto-detect local interfaces and their broadcast addresses
- After waking, ping/TCP-probe the host until it responds and report boot time
- An ARP-cache lookup to fill in a MAC from a hostname that was recently online
- A tiny HTTP relay so a phone can trigger wakes on the home LAN
