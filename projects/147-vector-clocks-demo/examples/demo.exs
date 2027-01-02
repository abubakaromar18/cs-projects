# Run with:  mix run examples/demo.exs
alias VectorClocks.{CausalBroadcast, Event, Scenario, Trace}

nodes = [:a, :b, :c]

script = [
  {:local, :a, "a-work"},
  {:send, :a, :b, "m1"},
  {:local, :c, "c-work"},
  {:send, :c, :b, "m2"},
  # The network reorders: m2 (sent later) arrives first.
  {:deliver, "m2"},
  {:deliver, "m1"},
  {:send, :b, :a, "m3"},
  {:local, :c, "c-more"},
  {:deliver, "m3"}
]

IO.puts("== Execution trace ==\n")
trace = Scenario.run(nodes, script)
IO.puts(Trace.format(trace, nodes))

IO.puts("\n== Concurrent pairs ==\n")

for {e, f} <- Trace.concurrent_pairs(trace) do
  IO.puts("  #{Event.name(e)} || #{Event.name(f)}")
end

IO.puts("\n== Sample relations ==\n")
by_name = Map.new(trace, &{Event.name(&1), &1})

for {x, y} <- [{"a1", "a3"}, {"c1", "a3"}, {"c3", "a3"}, {"b3", "a1"}] do
  IO.puts("  #{x} vs #{y}: #{Trace.relation(by_name[x], by_name[y])}")
end

IO.puts("\nVerified against happened-before graph: #{inspect(Trace.verify(trace))}")

IO.puts("\n== Causal broadcast ==\n")
{q, _a} = CausalBroadcast.broadcast(CausalBroadcast.new(:a), "question", "lunch?")
{_, b} = CausalBroadcast.receive_msg(CausalBroadcast.new(:b), q)
{r, _b} = CausalBroadcast.broadcast(b, "reply", "yes!")

c = CausalBroadcast.new(:c)
{now, c} = CausalBroadcast.receive_msg(c, r)

IO.puts(
  "  c receives reply first -> delivered #{inspect(now)}, buffered #{inspect(CausalBroadcast.buffered(c))}"
)

{now, c} = CausalBroadcast.receive_msg(c, q)
IO.puts("  c receives question    -> delivered #{inspect(now)}")
IO.puts("  c's delivery order: #{inspect(CausalBroadcast.delivered_log(c))}")
