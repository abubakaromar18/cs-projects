defmodule VectorClocks.Cluster do
  @moduledoc """
  A group of `VectorClocks.ProcessNode`s plus a simulated network.

  Sent messages are held *in flight* until explicitly delivered, so a test or
  demo decides the delivery order — including out-of-order and delayed
  delivery, which is exactly where vector clocks earn their keep.

      {:ok, c} = Cluster.start_link([:a, :b, :c])
      Cluster.local(c, :a, "compute")
      Cluster.send(c, :a, :b, "m1")
      Cluster.deliver(c, "m1")
      Cluster.trace(c)
  """

  use GenServer

  alias VectorClocks.{Event, ProcessNode}

  # ── Client API ────────────────────────────────────────────────────────────

  @spec start_link([term()], GenServer.options()) :: GenServer.on_start()
  def start_link(node_ids, opts \\ []) when is_list(node_ids) and node_ids != [] do
    GenServer.start_link(__MODULE__, node_ids, opts)
  end

  @spec stop(GenServer.server()) :: :ok
  def stop(cluster), do: GenServer.stop(cluster)

  @doc "The node ids in the order they were given."
  @spec node_ids(GenServer.server()) :: [term()]
  def node_ids(cluster), do: GenServer.call(cluster, :node_ids)

  @doc "Runs a local event on `node`."
  @spec local(GenServer.server(), term(), String.t()) :: Event.t()
  def local(cluster, node, label), do: GenServer.call(cluster, {:local, node, label})

  @doc """
  Sends a message from `from` to `to`. The label doubles as the message id,
  so it must be unique within the cluster. The message stays in flight
  until `deliver/2` is called.
  """
  @spec send(GenServer.server(), term(), term(), String.t()) :: {:ok, term()} | {:error, term()}
  def send(cluster, from, to, label), do: GenServer.call(cluster, {:send, from, to, label})

  @doc "Delivers one in-flight message by id."
  @spec deliver(GenServer.server(), term()) :: {:ok, Event.t()} | {:error, term()}
  def deliver(cluster, msg_id), do: GenServer.call(cluster, {:deliver, msg_id})

  @doc "Delivers every in-flight message in send order."
  @spec deliver_all(GenServer.server()) :: [Event.t()]
  def deliver_all(cluster) do
    Enum.map(pending(cluster), fn id ->
      {:ok, ev} = deliver(cluster, id)
      ev
    end)
  end

  @doc "Ids of messages still in flight, oldest first."
  @spec pending(GenServer.server()) :: [term()]
  def pending(cluster), do: GenServer.call(cluster, :pending)

  @doc "Current clock of every node."
  @spec clocks(GenServer.server()) :: %{term() => VectorClock.t()}
  def clocks(cluster), do: GenServer.call(cluster, :clocks)

  @doc "Every event from every node, grouped by node in node order."
  @spec trace(GenServer.server()) :: [Event.t()]
  def trace(cluster), do: GenServer.call(cluster, :trace)

  # ── Server callbacks ──────────────────────────────────────────────────────

  @impl true
  def init(node_ids) do
    if Enum.uniq(node_ids) != node_ids, do: raise(ArgumentError, "duplicate node ids")

    nodes =
      Map.new(node_ids, fn id ->
        {:ok, pid} = ProcessNode.start_link(id)
        {id, pid}
      end)

    # `in_flight` keeps insertion order via a list of ids + a map for lookup.
    {:ok, %{order: node_ids, nodes: nodes, in_flight: %{}, queue: [], used_ids: MapSet.new()}}
  end

  @impl true
  def handle_call(:node_ids, _from, s), do: {:reply, s.order, s}

  def handle_call({:local, node, label}, _from, s) do
    with {:ok, pid} <- fetch_node(s, node) do
      {:reply, ProcessNode.local_event(pid, label), s}
    else
      err -> {:reply, err, s}
    end
  end

  def handle_call({:send, from, to, label}, _from, s) do
    with {:ok, from_pid} <- fetch_node(s, from),
         {:ok, _} <- fetch_node(s, to),
         :ok <- fresh_id(s, label) do
      msg = ProcessNode.prepare_send(from_pid, label, to, label)

      s = %{
        s
        | in_flight: Map.put(s.in_flight, label, msg),
          queue: s.queue ++ [label],
          used_ids: MapSet.put(s.used_ids, label)
      }

      {:reply, {:ok, label}, s}
    else
      err -> {:reply, err, s}
    end
  end

  def handle_call({:deliver, msg_id}, _from, s) do
    case Map.pop(s.in_flight, msg_id) do
      {nil, _} ->
        {:reply, {:error, {:not_in_flight, msg_id}}, s}

      {msg, rest} ->
        event = ProcessNode.receive_message(Map.fetch!(s.nodes, msg.to), msg)
        {:reply, {:ok, event}, %{s | in_flight: rest, queue: List.delete(s.queue, msg_id)}}
    end
  end

  def handle_call(:pending, _from, s), do: {:reply, s.queue, s}

  def handle_call(:clocks, _from, s) do
    {:reply, Map.new(s.nodes, fn {id, pid} -> {id, ProcessNode.clock(pid)} end), s}
  end

  def handle_call(:trace, _from, s) do
    events = Enum.flat_map(s.order, fn id -> ProcessNode.events(Map.fetch!(s.nodes, id)) end)
    {:reply, events, s}
  end

  defp fetch_node(s, id) do
    case Map.fetch(s.nodes, id) do
      {:ok, pid} -> {:ok, pid}
      :error -> {:error, {:unknown_node, id}}
    end
  end

  defp fresh_id(s, id) do
    if MapSet.member?(s.used_ids, id), do: {:error, {:duplicate_message, id}}, else: :ok
  end
end
