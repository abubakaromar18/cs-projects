defmodule VectorClocks.Message do
  @moduledoc """
  A message in flight between two simulated processes. It piggybacks the
  sender's vector clock, which is all the receiver needs to update its own
  knowledge of causality.
  """

  @type t :: %__MODULE__{
          id: term(),
          from: term(),
          to: term(),
          label: String.t(),
          clock: VectorClock.t(),
          send_event: VectorClocks.Event.id()
        }

  @enforce_keys [:id, :from, :to, :label, :clock, :send_event]
  defstruct @enforce_keys
end
