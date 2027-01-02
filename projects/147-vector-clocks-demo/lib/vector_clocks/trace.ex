defmodule VectorClocks.Trace do
  @moduledoc """
  Analysis of a recorded execution (a list of `VectorClocks.Event`s).

  Two independent ways of deciding causality are provided:

    * `relation/2` — compares the events' vector clocks (O(n) per pair).
    * `happened_before_graph/1` — builds Lamport's happened-before relation
      directly from its definition: program order on each process plus
      send → receive edges, closed transitively.

  The core correctness property of vector clocks is that these two agree:
  `e → f  ⇔  VC(e) < VC(f)`. The test suite checks that on random executions.
  """

  alias VectorClocks.Event

  @doc "Causal relation of two events, derived from their clocks."
  @spec relation(Event.t(), Event.t()) :: VectorClock.ordering()
  def relation(%Event{clock: a}, %Event{clock: b}), do: VectorClock.compare(a, b)

  @doc "All unordered pairs of distinct events that are concurrent."
  @spec concurrent_pairs([Event.t()]) :: [{Event.t(), Event.t()}]
  def concurrent_pairs(events) do
    for {e, i} <- Enum.with_index(events),
        {f, j} <- Enum.with_index(events),
        i < j,
        relation(e, f) == :concurrent,
        do: {e, f}
  end

  @doc """
  The happened-before relation computed *without* vector clocks, as a map
  from event id to the set of event ids that causally precede it.
  """
  @spec happened_before_graph([Event.t()]) :: %{Event.id() => MapSet.t(Event.id())}
  def happened_before_graph(events) do
    # Direct predecessors: previous event on the same node, and the send
    # event for a receive.
    direct =
      events
      |> Enum.group_by(& &1.node)
      |> Enum.flat_map(fn {_node, evs} ->
        evs
        |> Enum.sort_by(fn %Event{id: {_, seq}} -> seq end)
        |> Enum.chunk_every(2, 1, :discard)
        |> Enum.map(fn [prev, next] -> {next.id, prev.id} end)
      end)
      |> Kernel.++(for %Event{kind: :receive, id: id, from: from} <- events, do: {id, from})
      |> Enum.group_by(&elem(&1, 0), &elem(&1, 1))

    ids = Enum.map(events, & &1.id)

    # Memoised DFS over predecessors computes the transitive closure.
    {closure, _} =
      Enum.reduce(ids, {%{}, direct}, fn id, {memo, direct} ->
        {_set, memo} = ancestors(id, direct, memo)
        {memo, direct}
      end)

    closure
  end

  defp ancestors(id, direct, memo) do
    case memo do
      %{^id => set} ->
        {set, memo}

      _ ->
        {set, memo} =
          direct
          |> Map.get(id, [])
          |> Enum.reduce({MapSet.new(), memo}, fn pred, {acc, memo} ->
            {pred_anc, memo} = ancestors(pred, direct, memo)
            {acc |> MapSet.put(pred) |> MapSet.union(pred_anc), memo}
          end)

        {set, Map.put(memo, id, set)}
    end
  end

  @doc """
  Checks that vector-clock ordering matches graph reachability for every
  pair of events. Returns `:ok` or `{:error, mismatches}`.
  """
  @spec verify([Event.t()]) :: :ok | {:error, [{Event.id(), Event.id(), atom(), boolean()}]}
  def verify(events) do
    graph = happened_before_graph(events)

    mismatches =
      for e <- events, f <- events, e.id != f.id, reduce: [] do
        acc ->
          by_graph = MapSet.member?(Map.fetch!(graph, f.id), e.id)
          by_clock = relation(e, f)

          if by_graph == (by_clock == :before),
            do: acc,
            else: [{e.id, f.id, by_clock, by_graph} | acc]
      end

    if mismatches == [], do: :ok, else: {:error, mismatches}
  end

  @doc """
  Pretty-prints a trace as a table: event, node, kind, label and clock.
  """
  @spec format([Event.t()], [term()]) :: String.t()
  def format(events, node_ids) do
    header = "event  kind     label         clock"

    rows =
      Enum.map(events, fn e ->
        kind =
          case e.kind do
            :send -> "send"
            :receive -> "recv"
            :local -> "local"
          end

        extra = if e.from, do: " (from #{Event.name(e.from)})", else: ""

        String.pad_trailing(Event.name(e), 7) <>
          String.pad_trailing(kind, 9) <>
          String.pad_trailing(e.label, 14) <>
          VectorClock.format(e.clock, node_ids) <> extra
      end)

    Enum.join([header | rows], "\n")
  end
end
