namespace TextRpg.Core.Engine;

/// <summary>A parsed command: a canonical verb plus the rest of the line as its argument.</summary>
public readonly record struct Command(string Verb, string Argument)
{
    public bool HasArgument => Argument.Length > 0;
}

/// <summary>
/// Turns free text into a <see cref="Command"/>. Handles single-letter shortcuts,
/// synonyms ("get"/"take"/"pick up"), bare directions ("north" means "go north")
/// and filler words ("the", "a").
/// </summary>
public static class CommandParser
{
    private static readonly Dictionary<string, string> Directions = new(StringComparer.OrdinalIgnoreCase)
    {
        ["n"] = "north", ["north"] = "north",
        ["s"] = "south", ["south"] = "south",
        ["e"] = "east",  ["east"] = "east",
        ["w"] = "west",  ["west"] = "west",
    };

    private static readonly Dictionary<string, string> Synonyms = new(StringComparer.OrdinalIgnoreCase)
    {
        ["go"] = "go", ["walk"] = "go", ["move"] = "go",
        ["look"] = "look", ["l"] = "look",
        ["take"] = "take", ["get"] = "take", ["grab"] = "take",
        ["drop"] = "drop",
        ["inventory"] = "inventory", ["inv"] = "inventory", ["i"] = "inventory",
        ["equip"] = "equip", ["wield"] = "equip", ["wear"] = "equip",
        ["use"] = "use", ["drink"] = "use", ["quaff"] = "use",
        ["stats"] = "stats", ["status"] = "stats", ["c"] = "stats",
        ["attack"] = "attack", ["a"] = "attack", ["fight"] = "attack", ["hit"] = "attack",
        ["flee"] = "flee", ["run"] = "flee",
        ["save"] = "save",
        ["load"] = "load",
        ["help"] = "help", ["h"] = "help", ["?"] = "help",
        ["quit"] = "quit", ["q"] = "quit", ["exit"] = "quit",
    };

    private static readonly HashSet<string> Filler = new(StringComparer.OrdinalIgnoreCase) { "the", "a", "an", "to", "up" };

    public static Command Parse(string? input)
    {
        var words = (input ?? string.Empty)
            .Split(' ', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
            .ToList();
        if (words.Count == 0) return new Command("", "");

        // "pick up X" → "take X"
        if (words.Count >= 2 && words[0].Equals("pick", StringComparison.OrdinalIgnoreCase)
                              && words[1].Equals("up", StringComparison.OrdinalIgnoreCase))
        {
            words.RemoveRange(0, 2);
            words.Insert(0, "take");
        }

        var first = words[0];
        var rest = words.Skip(1).Where(w => !Filler.Contains(w)).ToList();

        // A bare direction is shorthand for "go <direction>".
        if (Directions.TryGetValue(first, out var bareDir) && words.Count == 1)
            return new Command("go", bareDir);

        if (!Synonyms.TryGetValue(first, out var verb))
            return new Command(first.ToLowerInvariant(), string.Join(' ', rest));

        var argument = string.Join(' ', rest);
        if (verb == "go" && Directions.TryGetValue(argument, out var dir))
            argument = dir;
        return new Command(verb, argument);
    }
}
