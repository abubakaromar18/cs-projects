defmodule VectorClocks.ProcessNode do
  @moduledoc """
  A simulated distributed process, implemented as a `GenServer`.

  Each node owns a vector clock and applies the three textbook rules:

    1. **Local event** — increment own entry.
    2. **Send** — increment own entry, attach a copy of the clock to the message.
    3. **Receive** — merge the message's clock into the local one (point-wise
       max), then increment own entry.

  Every event is appended to the node's log together with the resulting
  clock, so the whole execution can be analysed afterwards.

  Nodes never talk to each other directly: `VectorClocks.Cluster` plays the
  role of the (possibly reordering) network. That keeps the simulation
  deterministic and free of call cycles.
  """

  use GenServer

  alias VectorClocks.{Event, Message}

  defmodule State do
    @moduledoc false
    defstruct [:id, clock: VectorClock.new(), seq: 0, log: []]
  end

  # ── Client API ────────────────────────────────────────────────────────────

  @spec start_link(term(), GenServer.options()) :: GenServer.on_start()
  def start_link(id, opts \\ []), do: GenServer.start_link(__MODULE__, id, opts)

  @doc "Performs an internal event."
  @spec local_event(GenServer.server(), String.t()) :: Event.t()
  def local_event(node, label), do: GenServer.call(node, {:local, label})

  @doc "Performs a send event and returns the message to put on the wire."
  @spec prepare_send(GenServer.server(), term(), term(), String.t()) :: Message.t()
  def prepare_send(node, msg_id, to, label), do: GenServer.call(node, {:send, msg_id, to, label})

  @doc "Delivers an incoming message, performing a receive event."
  @spec receive_message(GenServer.server(), Message.t()) :: Event.t()
  def receive_message(node, %Message{} = msg), do: GenServer.call(node, {:receive, msg})

  @doc "The node's current vector clock."
  @spec clock(GenServer.server()) :: VectorClock.t()
  def clock(node), do: GenServer.call(node, :clock)

  @doc "All events performed so far, oldest first."
  @spec events(GenServer.server()) :: [Event.t()]
  def events(node), do: GenServer.call(node, :events)

  # ── Server callbacks ──────────────────────────────────────────────────────

  @impl true
  def init(id), do: {:ok, %State{id: id}}

  @impl true
  def handle_call({:local, label}, _from, state) do
    {event, state} = record(state, :local, label, state.clock, [])
    {:reply, event, state}
  end

  def handle_call({:send, msg_id, to, label}, _from, state) do
    {event, state} = record(state, :send, label, state.clock, msg: msg_id)

    msg = %Message{
      id: msg_id,
      from: state.id,
      to: to,
      label: label,
      clock: event.clock,
      send_event: event.id
    }

    {:reply, msg, state}
  end

  def handle_call({:receive, %Message{to: to} = msg}, _from, %State{id: to} = state) do
    merged = VectorClock.merge(state.clock, msg.clock)
    {event, state} = record(state, :receive, msg.label, merged, msg: msg.id, from: msg.send_event)
    {:reply, event, state}
  end

  def handle_call({:receive, %Message{to: other}}, _from, state) do
    {:reply, {:error, {:wrong_recipient, other}}, state}
  end

  def handle_call(:clock, _from, state), do: {:reply, state.clock, state}
  def handle_call(:events, _from, state), do: {:reply, Enum.reverse(state.log), state}

  # Applies rule "increment own entry" on top of `base_clock` and logs the event.
  defp record(state, kind, label, base_clock, extra) do
    seq = state.seq + 1
    clock = VectorClock.increment(base_clock, state.id)

    event =
      struct!(
        Event,
        [id: {state.id, seq}, node: state.id, kind: kind, label: label, clock: clock] ++ extra
      )

    {event, %{state | clock: clock, seq: seq, log: [event | state.log]}}
  end
end
