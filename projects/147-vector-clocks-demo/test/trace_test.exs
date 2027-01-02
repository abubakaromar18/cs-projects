defmodule VectorClocks.TraceTest do
  use ExUnit.Case, async: true

  alias VectorClocks.{Scenario, Trace}

  @classic [
    {:local, :a, "a-work"},
    {:send, :a, :b, "m1"},
    {:local, :c, "c-work"},
    {:send, :c, :b, "m2"},
    {:deliver, "m2"},
    {:deliver, "m1"},
    {:send, :b, :a, "m3"},
    {:deliver, "m3"}
  ]

  test "graph-based happened-before matches hand-derived facts" do
    trace = Scenario.run([:a, :b, :c], @classic)
    graph = Trace.happened_before_graph(trace)
    # a's receive of m3 is preceded by everything c did (via b).
    assert MapSet.member?(graph[{:a, 3}], {:c, 1})
    assert MapSet.member?(graph[{:a, 3}], {:c, 2})
    # c never heard from anyone.
    assert graph[{:c, 2}] == MapSet.new([{:c, 1}])
  end

  test "classic scenario verifies" do
    assert :ok = Trace.verify(Scenario.run([:a, :b, :c], @classic))
  end

  test "verify catches a corrupted clock" do
    [first | rest] = Scenario.run([:a, :b, :c], @classic)
    bogus = %{first | clock: VectorClock.from_map(a: 99, b: 99, c: 99)}
    assert {:error, [_ | _]} = Trace.verify([bogus | rest])
  end

  # Core property: VC(e) < VC(f)  <=>  e happened-before f, on random runs
  # with random message reordering.
  for seed <- 1..40 do
    test "vector clocks characterise causality (random seed #{seed})" do
      nodes = [:p, :q, :r, :s]
      script = Scenario.random(nodes, 40, unquote(seed))
      assert :ok = Trace.verify(Scenario.run(nodes, script))
    end
  end

  test "random scripts are deterministic per seed" do
    assert Scenario.random([:a, :b], 20, 7) == Scenario.random([:a, :b], 20, 7)
  end

  test "format renders one row per event" do
    trace = Scenario.run([:a, :b, :c], @classic)
    out = Trace.format(trace, [:a, :b, :c])
    assert out =~ "a3     recv     m3            [a:3 b:3 c:2] (from b3)"
    assert length(String.split(out, "\n")) == length(trace) + 1
  end
end
