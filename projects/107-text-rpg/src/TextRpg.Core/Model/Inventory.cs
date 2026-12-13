namespace TextRpg.Core.Model;

/// <summary>
/// A bounded bag of items that stacks duplicates. Capacity limits the number of
/// <em>distinct</em> item kinds (slots), not the total count, the way many RPGs do it.
/// Internally a dictionary of id → count, with insertion order kept in a list so
/// listings are stable.
/// </summary>
public sealed class Inventory
{
    private readonly Dictionary<string, int> _counts = new(StringComparer.OrdinalIgnoreCase);
    private readonly List<string> _order = new();

    public Inventory(int capacity = 8)
    {
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(capacity);
        Capacity = capacity;
    }

    public int Capacity { get; }
    public int SlotsUsed => _order.Count;
    public bool IsEmpty => _order.Count == 0;

    /// <summary>Items in the order they were first picked up, with stack sizes.</summary>
    public IEnumerable<(Item Item, int Count)> Stacks =>
        _order.Select(id => (ItemCatalog.Get(id), _counts[id]));

    public int CountOf(string id) => _counts.TryGetValue(id, out var n) ? n : 0;
    public bool Contains(string id) => CountOf(id) > 0;

    /// <summary>Adds one or more of an item. Returns false (and changes nothing) if a new slot is needed but none is free.</summary>
    public bool Add(string id, int count = 1)
    {
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(count);
        var item = ItemCatalog.Get(id); // validates the id, normalises casing
        if (_counts.TryGetValue(item.Id, out var existing))
        {
            _counts[item.Id] = existing + count;
            return true;
        }
        if (SlotsUsed >= Capacity) return false;
        _counts[item.Id] = count;
        _order.Add(item.Id);
        return true;
    }

    /// <summary>Removes one of an item. Returns false if none were held.</summary>
    public bool Remove(string id)
    {
        if (!_counts.TryGetValue(id, out var n)) return false;
        var canonical = ItemCatalog.Get(id).Id;
        if (n == 1)
        {
            _counts.Remove(canonical);
            _order.Remove(canonical);
        }
        else
        {
            _counts[canonical] = n - 1;
        }
        return true;
    }

    /// <summary>
    /// Finds an item by fuzzy name: exact id, exact name, then unique prefix/substring
    /// of the name (case-insensitive). Lets players type "use potion" or "equip iron".
    /// </summary>
    public Item? Find(string query) => FindByName(_order.Select(ItemCatalog.Get), query);

    internal static Item? FindByName(IEnumerable<Item> candidates, string query)
    {
        query = query.Trim();
        if (query.Length == 0) return null;
        var list = candidates.ToList();
        var exact = list.FirstOrDefault(i =>
            i.Id.Equals(query, StringComparison.OrdinalIgnoreCase) ||
            i.Name.Equals(query, StringComparison.OrdinalIgnoreCase));
        if (exact is not null) return exact;
        var partial = list.Where(i => i.Name.Contains(query, StringComparison.OrdinalIgnoreCase)).ToList();
        return partial.Count == 1 ? partial[0] : null;
    }

    /// <summary>Flattened snapshot used by the save system.</summary>
    public Dictionary<string, int> ToDictionary() =>
        _order.ToDictionary(id => id, id => _counts[id]);

    public int TotalValue => _order.Sum(id => ItemCatalog.Get(id).Value * _counts[id]);
}
