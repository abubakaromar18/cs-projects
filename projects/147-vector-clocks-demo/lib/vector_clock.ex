defmodule VectorClock do
  @moduledoc """
  A purely functional vector clock.

  A vector clock maps each process id to the number of events that process
  is known to have performed. Comparing two clocks tells us whether one event
  *happened before* another (Lamport's `→` relation) or whether the two are
  *concurrent* — something plain Lamport timestamps cannot tell apart.

  Missing entries are treated as `0`, so clocks over different sets of
  processes can still be compared and merged.

      iex> a = VectorClock.new() |> VectorClock.increment(:a)
      iex> b = VectorClock.merge(VectorClock.new(), a) |> VectorClock.increment(:b)
      iex> VectorClock.compare(a, b)
      :before
  """

  @typedoc "A process identifier: any term usable as a map key."
  @type pid_key :: term()

  @opaque t :: %__MODULE__{entries: %{optional(pid_key()) => non_neg_integer()}}

  @typedoc "Result of comparing two clocks."
  @type ordering :: :before | :after | :equal | :concurrent

  defstruct entries: %{}

  @doc "An empty clock: no events known from any process."
  @spec new() :: t()
  def new, do: %__MODULE__{}

  @doc """
  Builds a clock from a map or keyword list. Zero entries are dropped so that
  equal clocks always have equal representations.
  """
  @spec from_map(map() | keyword()) :: t()
  def from_map(map) do
    entries =
      map
      |> Enum.reject(fn {_k, v} -> v == 0 end)
      |> Map.new(fn
        {k, v} when is_integer(v) and v > 0 -> {k, v}
        {k, v} -> raise ArgumentError, "invalid counter #{inspect(v)} for #{inspect(k)}"
      end)

    %__MODULE__{entries: entries}
  end

  @doc "Returns the clock as a plain map."
  @spec to_map(t()) :: map()
  def to_map(%__MODULE__{entries: e}), do: e

  @doc "The counter for `pid` (0 if unknown)."
  @spec get(t(), pid_key()) :: non_neg_integer()
  def get(%__MODULE__{entries: e}, pid), do: Map.get(e, pid, 0)

  @doc "Records one local event at `pid` (rule 1 of the vector clock algorithm)."
  @spec increment(t(), pid_key()) :: t()
  def increment(%__MODULE__{entries: e} = clock, pid) do
    %{clock | entries: Map.update(e, pid, 1, &(&1 + 1))}
  end

  @doc """
  Point-wise maximum of two clocks. On receipt of a message a process merges
  the sender's clock into its own and then increments its own entry
  (rule 2 of the algorithm).
  """
  @spec merge(t(), t()) :: t()
  def merge(%__MODULE__{entries: a}, %__MODULE__{entries: b}) do
    %__MODULE__{entries: Map.merge(a, b, fn _k, x, y -> max(x, y) end)}
  end

  @doc """
  Compares two clocks.

    * `:equal`      — identical knowledge
    * `:before`     — `a` happened before `b` (a ≤ b everywhere, and a ≠ b)
    * `:after`      — `b` happened before `a`
    * `:concurrent` — neither dominates the other
  """
  @spec compare(t(), t()) :: ordering()
  def compare(%__MODULE__{} = a, %__MODULE__{} = b) do
    case {leq?(a, b), leq?(b, a)} do
      {true, true} -> :equal
      {true, false} -> :before
      {false, true} -> :after
      {false, false} -> :concurrent
    end
  end

  @doc "True if `a` happened strictly before `b`."
  @spec before?(t(), t()) :: boolean()
  def before?(a, b), do: compare(a, b) == :before

  @doc "True if neither clock happened before the other."
  @spec concurrent?(t(), t()) :: boolean()
  def concurrent?(a, b), do: compare(a, b) == :concurrent

  @doc "True if `a` is less than or equal to `b` in every component."
  @spec leq?(t(), t()) :: boolean()
  def leq?(%__MODULE__{entries: a}, %__MODULE__{} = b) do
    Enum.all?(a, fn {k, v} -> v <= get(b, k) end)
  end

  @doc "Sum of all counters — the total number of events this clock has seen."
  @spec size(t()) :: non_neg_integer()
  def size(%__MODULE__{entries: e}), do: e |> Map.values() |> Enum.sum()

  @doc """
  Renders a clock as `[a:1 b:0 c:2]` over the given ordered list of pids,
  which keeps columns aligned when printing a whole trace.
  """
  @spec format(t(), [pid_key()]) :: String.t()
  def format(clock, pids) do
    inner = Enum.map_join(pids, " ", fn p -> "#{p}:#{get(clock, p)}" end)
    "[" <> inner <> "]"
  end

  defimpl Inspect do
    def inspect(clock, _opts) do
      pids = clock |> VectorClock.to_map() |> Map.keys() |> Enum.sort()
      "#VectorClock<" <> VectorClock.format(clock, pids) <> ">"
    end
  end
end
