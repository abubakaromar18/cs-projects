defmodule VectorClocks.CausalBroadcast do
  @moduledoc """
  Causal-order broadcast (Birman–Schiper–Stephenson), a classic application
  of vector clocks.

  Each process keeps a vector `delivered` counting, per sender, how many of
  that sender's broadcasts it has delivered. A broadcast from `s` is stamped
  with the sender's vector after incrementing `s`'s own entry. A receiver
  delivers a message `m` from `s` only when

      m.clock[s] == delivered[s] + 1          # next message from s
      m.clock[k] <= delivered[k]  for k ≠ s   # everything s had seen

  Otherwise `m` waits in a buffer. This guarantees that if broadcast `m1`
  causally precedes `m2`, every process delivers `m1` first — even when the
  network hands them over in the opposite order.

  This module is purely functional; the demo and tests drive it directly.
  """

  @type msg :: %{id: term(), sender: term(), clock: VectorClock.t(), payload: term()}

  @type t :: %__MODULE__{
          id: term(),
          delivered: VectorClock.t(),
          buffer: [msg()],
          log: [term()]
        }

  defstruct [:id, delivered: VectorClock.new(), buffer: [], log: []]

  @doc "A fresh process state."
  @spec new(term()) :: t()
  def new(id), do: %__MODULE__{id: id}

  @doc """
  Broadcasts `payload`. The sender delivers its own message immediately.
  Returns the message to be sent to every other process.
  """
  @spec broadcast(t(), term(), term()) :: {msg(), t()}
  def broadcast(%__MODULE__{} = p, msg_id, payload) do
    clock = VectorClock.increment(p.delivered, p.id)
    msg = %{id: msg_id, sender: p.id, clock: clock, payload: payload}
    {msg, %{p | delivered: clock, log: [msg_id | p.log]}}
  end

  @doc "True if `msg` can be delivered given what has been delivered so far."
  @spec deliverable?(VectorClock.t(), msg()) :: boolean()
  def deliverable?(delivered, %{sender: s, clock: clock}) do
    VectorClock.get(clock, s) == VectorClock.get(delivered, s) + 1 and
      clock
      |> VectorClock.to_map()
      |> Enum.all?(fn {k, v} -> k == s or v <= VectorClock.get(delivered, k) end)
  end

  @doc """
  Handles a message arriving from the network. It is buffered, then every
  message that has become deliverable is delivered (possibly a cascade).
  Returns the ids delivered by this step, in order.
  """
  @spec receive_msg(t(), msg()) :: {[term()], t()}
  def receive_msg(%__MODULE__{} = p, msg) do
    flush(%{p | buffer: p.buffer ++ [msg]}, [])
  end

  defp flush(p, acc) do
    case Enum.split_with(p.buffer, &deliverable?(p.delivered, &1)) do
      {[], _} ->
        {Enum.reverse(acc), p}

      {[m | more], rest} ->
        p = %{
          p
          | delivered: VectorClock.merge(p.delivered, m.clock),
            buffer: more ++ rest,
            log: [m.id | p.log]
        }

        flush(p, [m.id | acc])
    end
  end

  @doc "Delivered message ids, oldest first."
  @spec delivered_log(t()) :: [term()]
  def delivered_log(%__MODULE__{log: log}), do: Enum.reverse(log)

  @doc "Ids of messages waiting for their causal predecessors."
  @spec buffered(t()) :: [term()]
  def buffered(%__MODULE__{buffer: b}), do: Enum.map(b, & &1.id)
end
