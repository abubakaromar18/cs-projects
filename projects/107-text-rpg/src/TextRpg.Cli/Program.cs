using TextRpg.Core.Engine;
using TextRpg.Core.Persistence;

// Text RPG command-line front end.
//
//   textrpg [--seed N] [--saves DIR] [--name NAME]
//
// All game logic lives in TextRpg.Core; this file only wires Console I/O to Game.Execute.

int? seed = null;
var saveDir = Path.Combine(Environment.CurrentDirectory, "saves");
string? name = null;

for (var i = 0; i < args.Length; i++)
{
    switch (args[i])
    {
        case "--seed" when i + 1 < args.Length && int.TryParse(args[i + 1], out var s):
            seed = s; i++; break;
        case "--saves" when i + 1 < args.Length:
            saveDir = args[++i]; break;
        case "--name" when i + 1 < args.Length:
            name = args[++i]; break;
        case "-h" or "--help":
            Console.WriteLine("usage: textrpg [--seed N] [--saves DIR] [--name NAME]");
            return 0;
        default:
            Console.Error.WriteLine($"Unknown argument '{args[i]}'. Try --help.");
            return 2;
    }
}

Console.WriteLine("""
     _____         _     ____  ____   ____
    |_   _|____  _| |_  |  _ \|  _ \ / ___|
      | |/ _ \ \/ / __| | |_) | |_) | |  _
      | |  __/>  <| |_  |  _ <|  __/| |_| |
      |_|\___/_/\_\\__| |_| \_\_|    \____|
    """);

if (name is null)
{
    Console.Write("What is your name, adventurer? ");
    name = Console.ReadLine() ?? "Hero";
}

var game = Game.NewGame(name, new SystemRandom(seed), new SaveManager(saveDir));
Console.WriteLine();
Console.WriteLine(game.Intro());

while (true)
{
    Console.Write("\n> ");
    var line = Console.ReadLine();
    if (line is null) break; // EOF (Ctrl-D or end of piped input)
    var result = game.Execute(line);
    if (result.Text.Length > 0) Console.WriteLine(result.Text);
    if (result.ExitRequested) break;
}
return 0;
