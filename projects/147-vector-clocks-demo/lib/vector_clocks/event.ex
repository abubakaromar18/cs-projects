defmodule VectorClocks.Event do
  @moduledoc """
  One event recorded by a process, stamped with the vector clock the process
  held *after* the event took place.

    * `:local`   — internal computation
    * `:send`    — a message left this process (`msg` is its id)
    * `:receive` — a message arrived (`msg` is its id, `from` the sending event)
  """

  @type kind :: :local | :send | :receive
  @type id :: {node :: term(), seq :: pos_integer()}

  @type t :: %__MODULE__{
          id: id(),
          node: term(),
          kind: kind(),
          label: String.t(),
          clock: VectorClock.t(),
          msg: term() | nil,
          from: id() | nil
        }

  @enforce_keys [:id, :node, :kind, :label, :clock]
  defstruct [:id, :node, :kind, :label, :clock, msg: nil, from: nil]

  @doc "Short human-readable name like `a2`."
  @spec name(t() | id()) :: String.t()
  def name(%__MODULE__{id: id}), do: name(id)
  def name({node, seq}), do: "#{node}#{seq}"
end
