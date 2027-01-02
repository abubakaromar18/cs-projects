defmodule VectorClocks.ClusterTest do
  use ExUnit.Case, async: true

  alias VectorClocks.{Cluster, Trace}

  setup do
    {:ok, c} = Cluster.start_link([:a, :b, :c])
    %{c: c}
  end

  defp m(clock), do: VectorClock.to_map(clock)

  test "local events increment the node's own entry", %{c: c} do
    Cluster.local(c, :a, "x")
    ev = Cluster.local(c, :a, "y")
    assert ev.id == {:a, 2}
    assert m(ev.clock) == %{a: 2}
  end

  test "send/receive merges clocks and increments receiver", %{c: c} do
    Cluster.local(c, :a, "x")
    {:ok, "m1"} = Cluster.send(c, :a, :b, "m1")
    Cluster.local(c, :b, "y")
    {:ok, recv} = Cluster.deliver(c, "m1")
    assert recv.kind == :receive
    assert recv.from == {:a, 2}
    assert m(recv.clock) == %{a: 2, b: 2}
  end

  test "messages stay in flight until delivered, in any order", %{c: c} do
    {:ok, _} = Cluster.send(c, :a, :c, "m1")
    {:ok, _} = Cluster.send(c, :b, :c, "m2")
    assert Cluster.pending(c) == ["m1", "m2"]
    {:ok, _} = Cluster.deliver(c, "m2")
    assert Cluster.pending(c) == ["m1"]
    assert [_] = Cluster.deliver_all(c)
    assert Cluster.pending(c) == []
    assert m(Cluster.clocks(c)[:c]) == %{a: 1, b: 1, c: 2}
  end

  test "errors for unknown nodes, duplicate ids and unknown messages", %{c: c} do
    assert {:error, {:unknown_node, :z}} = Cluster.send(c, :a, :z, "m")
    assert {:error, {:unknown_node, :z}} = Cluster.local(c, :z, "m")
    {:ok, _} = Cluster.send(c, :a, :b, "m")
    assert {:error, {:duplicate_message, "m"}} = Cluster.send(c, :a, :c, "m")
    assert {:error, {:not_in_flight, "nope"}} = Cluster.deliver(c, "nope")
  end

  test "transitive causality through a relay", %{c: c} do
    a1 = Cluster.local(c, :a, "start")
    {:ok, _} = Cluster.send(c, :a, :b, "m1")
    {:ok, _} = Cluster.deliver(c, "m1")
    {:ok, _} = Cluster.send(c, :b, :c, "m2")
    {:ok, c_recv} = Cluster.deliver(c, "m2")
    c_local = Cluster.local(c, :c, "unrelated?")
    assert Trace.relation(a1, c_recv) == :before
    assert Trace.relation(a1, c_local) == :before
  end

  test "independent events are concurrent", %{c: c} do
    a1 = Cluster.local(c, :a, "x")
    b1 = Cluster.local(c, :b, "y")
    assert Trace.relation(a1, b1) == :concurrent
    assert [{_, _}] = Trace.concurrent_pairs([a1, b1])
  end
end
