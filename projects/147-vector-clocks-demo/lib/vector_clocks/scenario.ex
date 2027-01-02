defmodule VectorClocks.Scenario do
  @moduledoc """
  Runs scripted or randomly generated executions on a `VectorClocks.Cluster`.

  A script is a list of steps:

      {:local, node, label}
      {:send, from, to, label}     # label is also the message id
      {:deliver, label}
      :deliver_all
  """

  alias VectorClocks.Cluster

  @type step ::
          {:local, term(), String.t()}
          | {:send, term(), term(), String.t()}
          | {:deliver, String.t()}
          | :deliver_all

  @doc """
  Runs `script` on a fresh cluster of `node_ids`, returning the trace.
  Any message still in flight at the end is left undelivered.
  """
  @spec run([term()], [step()]) :: [VectorClocks.Event.t()]
  def run(node_ids, script) do
    {:ok, c} = Cluster.start_link(node_ids)

    try do
      Enum.each(script, &step!(c, &1))
      Cluster.trace(c)
    after
      Cluster.stop(c)
    end
  end

  defp step!(c, {:local, node, label}), do: Cluster.local(c, node, label)
  defp step!(c, {:send, from, to, label}), do: {:ok, _} = Cluster.send(c, from, to, label)
  defp step!(c, {:deliver, id}), do: {:ok, _} = Cluster.deliver(c, id)
  defp step!(c, :deliver_all), do: Cluster.deliver_all(c)

  @doc """
  Generates a random, valid script of `steps` steps over `node_ids`,
  deterministically from `seed`. Messages are delivered in random order,
  so the script exercises reordering.
  """
  @spec random([term()], pos_integer(), integer()) :: [step()]
  def random(node_ids, steps, seed) do
    :rand.seed(:exsss, {seed, seed * 7 + 1, seed * 13 + 2})

    {script, _pending, _n} =
      Enum.reduce(1..steps, {[], [], 0}, fn _, {acc, pending, n} ->
        choice = if pending == [], do: :rand.uniform(2), else: :rand.uniform(3)

        case choice do
          1 ->
            {[{:local, Enum.random(node_ids), "l#{n}"} | acc], pending, n + 1}

          2 ->
            from = Enum.random(node_ids)
            to = Enum.random((node_ids -- [from]) |> fallback(from))
            id = "m#{n}"
            {[{:send, from, to, id} | acc], [id | pending], n + 1}

          3 ->
            id = Enum.random(pending)
            {[{:deliver, id} | acc], List.delete(pending, id), n}
        end
      end)

    Enum.reverse(script)
  end

  # With a single node, allow sending to self.
  defp fallback([], self), do: [self]
  defp fallback(list, _), do: list
end
