# 147 · Vector Clocks Demo

**Language:** Elixir · **Level:** Intermediate · **Area:** Distributed Systems

A simulation of processes exchanging messages over an unreliable, reordering
network, where every process tracks causality with a **vector clock**. It
records each event with its clock, tells you which events *happened before*
others and which are *concurrent*, and checks that the clocks agree with
Lamport's happened-before relation computed straight from its definition.
It also includes **causal-order broadcast**, a classic use of vector clocks.

## Key CS concepts

- **Happened-before (→)**: Lamport's partial order. It is built from program
  order on each process plus send → receive edges, closed under transitivity.
- **Vector clocks**: one counter per process. The three rules are: increment
  on a local event; increment and attach on send; point-wise max then
  increment on receive.
- **Characterisation theorem**: `e → f ⇔ VC(e) < VC(f)`. Unlike Lamport
  scalar timestamps, vector clocks also detect **concurrency** (`e ∥ f`).
- **Causal broadcast** (Birman–Schiper–Stephenson): messages that arrive too
  early are held back until their causal predecessors have been delivered.
- **Actor model / OTP**: each process is a `GenServer`. A `Cluster`
  GenServer plays the network and controls delivery order, which keeps the
  simulation deterministic.
- **Transitive closure** via memoised DFS, used to check the clocks
  independently.

## Layout

```
lib/
  vector_clock.ex                 # pure, immutable vector clock (new/increment/merge/compare)
  vector_clocks/event.ex          # recorded event + clock
  vector_clocks/message.ex        # in-flight message piggybacking a clock
  vector_clocks/process_node.ex   # GenServer process applying the clock rules
  vector_clocks/cluster.ex        # GenServer network: holds messages until delivered
  vector_clocks/trace.ex          # analysis: relations, concurrent pairs, graph check, pretty print
  vector_clocks/causal_broadcast.ex  # causal-order delivery with hold-back buffer
  vector_clocks/scenario.ex       # scripted + seeded random executions
examples/demo.exs
test/                             # ExUnit tests: unit, scenario and property-style
```

## Build, run, test

Requires Elixir ≥ 1.14 (no external dependencies).

```bash
mix compile
mix run examples/demo.exs
mix test
```

The suite has 64 tests and 1 doctest. It includes 40 seeded random
executions with random message reordering, each checking the
characterisation theorem for every pair of events. It also delivers a causal
chain of broadcasts in every one of the 24 possible arrival orders.

## Example output

```
event  kind     label         clock
a1     local    a-work        [a:1 b:0 c:0]
a2     send     m1            [a:2 b:0 c:0]
a3     recv     m3            [a:3 b:3 c:2] (from b3)
b1     recv     m2            [a:0 b:1 c:2] (from c2)
b2     recv     m1            [a:2 b:2 c:2] (from a2)
b3     send     m3            [a:2 b:3 c:2]
c1     local    c-work        [a:0 b:0 c:1]
c2     send     m2            [a:0 b:0 c:2]
c3     local    c-more        [a:0 b:0 c:3]

  c1 vs a3: before
  c3 vs a3: concurrent
Verified against happened-before graph: :ok

== Causal broadcast ==
  c receives reply first -> delivered [], buffered ["reply"]
  c receives question    -> delivered ["question", "reply"]
```

## Library usage

```elixir
alias VectorClocks.{Cluster, Trace}
{:ok, c} = Cluster.start_link([:a, :b])
e1 = Cluster.local(c, :a, "write x")
{:ok, _} = Cluster.send(c, :a, :b, "m1")
{:ok, e2} = Cluster.deliver(c, "m1")
Trace.relation(e1, e2)   #=> :before
```

## Possible extensions

- Draw space-time diagrams (SVG or Mermaid) from a trace.
- Use **dotted version vectors** or **interval tree clocks** so processes can
  join and leave without the clock growing forever.
- Build a key-value store with sibling detection, the way Dynamo and Riak use
  version vectors to find conflicting writes.
- Run nodes across real distributed Erlang nodes (`Node.connect/1`) with
  random network delays.
- Add Lamport scalar clocks next to the vector clocks to show which orderings
  they cannot tell apart.
