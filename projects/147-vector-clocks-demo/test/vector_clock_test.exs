defmodule VectorClockTest do
  use ExUnit.Case, async: true
  doctest VectorClock

  defp vc(kw), do: VectorClock.from_map(kw)

  test "new clock is empty and equal to itself" do
    assert VectorClock.compare(VectorClock.new(), VectorClock.new()) == :equal
    assert VectorClock.get(VectorClock.new(), :a) == 0
  end

  test "increment bumps only the given entry" do
    c = VectorClock.new() |> VectorClock.increment(:a) |> VectorClock.increment(:a)
    assert VectorClock.get(c, :a) == 2
    assert VectorClock.get(c, :b) == 0
  end

  test "merge is point-wise max" do
    m = VectorClock.merge(vc(a: 3, b: 1), vc(b: 4, c: 2))
    assert VectorClock.to_map(m) == %{a: 3, b: 4, c: 2}
  end

  test "merge is commutative, associative and idempotent" do
    x = vc(a: 1, b: 5)
    y = vc(b: 2, c: 3)
    z = vc(a: 4, c: 1)
    assert VectorClock.merge(x, y) == VectorClock.merge(y, x)

    assert VectorClock.merge(VectorClock.merge(x, y), z) ==
             VectorClock.merge(x, VectorClock.merge(y, z))

    assert VectorClock.merge(x, x) == x
  end

  test "compare detects before / after / concurrent" do
    assert VectorClock.compare(vc(a: 1), vc(a: 1, b: 1)) == :before
    assert VectorClock.compare(vc(a: 2, b: 1), vc(a: 1, b: 1)) == :after
    assert VectorClock.compare(vc(a: 1), vc(b: 1)) == :concurrent
    assert VectorClock.concurrent?(vc(a: 2, b: 1), vc(a: 1, b: 2))
    assert VectorClock.before?(vc(a: 1), vc(a: 2))
  end

  test "missing entries count as zero" do
    assert VectorClock.compare(vc(a: 1, b: 0), vc(a: 1)) == :equal
    assert vc(a: 0) == VectorClock.new()
  end

  test "from_map rejects invalid counters" do
    assert_raise ArgumentError, fn -> vc(a: -1) end
  end

  test "format and inspect" do
    assert VectorClock.format(vc(a: 1, c: 2), [:a, :b, :c]) == "[a:1 b:0 c:2]"
    assert inspect(vc(b: 1, a: 2)) == "#VectorClock<[a:2 b:1]>"
    assert VectorClock.size(vc(a: 2, b: 3)) == 5
  end
end
