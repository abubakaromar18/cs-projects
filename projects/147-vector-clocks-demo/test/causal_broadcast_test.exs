defmodule VectorClocks.CausalBroadcastTest do
  use ExUnit.Case, async: true

  alias VectorClocks.CausalBroadcast, as: CB

  test "out-of-order arrival is buffered until the cause is delivered" do
    a = CB.new(:a)
    b = CB.new(:b)
    c = CB.new(:c)

    {m1, a} = CB.broadcast(a, "m1", "question")
    # b sees m1 and replies: m2 causally depends on m1.
    {["m1"], b} = CB.receive_msg(b, m1)
    {m2, _b} = CB.broadcast(b, "m2", "answer")

    # The network delivers the answer to c before the question.
    {[], c} = CB.receive_msg(c, m2)
    assert CB.buffered(c) == ["m2"]
    {delivered, c} = CB.receive_msg(c, m1)
    assert delivered == ["m1", "m2"]
    assert CB.delivered_log(c) == ["m1", "m2"]
    assert CB.buffered(c) == []
    assert CB.delivered_log(a) == ["m1"]
  end

  test "FIFO per sender: second message waits for the first" do
    a = CB.new(:a)
    {m1, a} = CB.broadcast(a, "m1", 1)
    {m2, _a} = CB.broadcast(a, "m2", 2)
    b = CB.new(:b)
    {[], b} = CB.receive_msg(b, m2)
    {["m1", "m2"], _} = CB.receive_msg(b, m1)
  end

  test "concurrent broadcasts may be delivered in either order" do
    {x, _} = CB.broadcast(CB.new(:a), "x", nil)
    {y, _} = CB.broadcast(CB.new(:b), "y", nil)
    {["y"], r} = CB.receive_msg(CB.new(:c), y)
    {["x"], _} = CB.receive_msg(r, x)
  end

  test "deliverable? rule" do
    delivered = VectorClock.from_map(a: 1)
    ok = %{sender: :b, clock: VectorClock.from_map(a: 1, b: 1)}
    too_new = %{sender: :b, clock: VectorClock.from_map(a: 2, b: 1)}
    gap = %{sender: :b, clock: VectorClock.from_map(b: 2)}
    assert CB.deliverable?(delivered, ok)
    refute CB.deliverable?(delivered, too_new)
    refute CB.deliverable?(delivered, gap)
  end

  test "random arrival orders always respect causality" do
    # Build a causal chain of broadcasts among three processes, then deliver
    # them to a fresh observer in every permutation.
    {m1, a} = CB.broadcast(CB.new(:a), "m1", nil)
    {_, b} = CB.receive_msg(CB.new(:b), m1)
    {m2, b} = CB.broadcast(b, "m2", nil)
    {m3, _a} = CB.broadcast(a, "m3", nil)
    {m4, _b} = CB.broadcast(b, "m4", nil)
    msgs = [m1, m2, m3, m4]

    for perm <- permutations(msgs) do
      obs =
        Enum.reduce(perm, CB.new(:obs), fn m, p ->
          {_, p} = CB.receive_msg(p, m)
          p
        end)

      log = CB.delivered_log(obs)
      assert Enum.sort(log) == ["m1", "m2", "m3", "m4"]
      assert idx(log, "m1") < idx(log, "m2")
      assert idx(log, "m1") < idx(log, "m3")
      assert idx(log, "m2") < idx(log, "m4")
    end
  end

  defp idx(list, x), do: Enum.find_index(list, &(&1 == x))
  defp permutations([]), do: [[]]
  defp permutations(l), do: for(x <- l, rest <- permutations(l -- [x]), do: [x | rest])
end
