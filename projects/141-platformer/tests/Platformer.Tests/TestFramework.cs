using System.Diagnostics;
using System.Reflection;

namespace Platformer.Tests;

/// <summary>Marks a public instance method as a test case.</summary>
[AttributeUsage(AttributeTargets.Method)]
public sealed class TestAttribute : Attribute;

public sealed class AssertionException(string message) : Exception(message);

/// <summary>Minimal assertion helpers (an xUnit-style subset).</summary>
public static class Assert
{
    public static void True(bool condition, string? message = null)
    {
        if (!condition) throw new AssertionException(message ?? "Expected true.");
    }

    public static void False(bool condition, string? message = null) => True(!condition, message ?? "Expected false.");

    public static void Equal<T>(T expected, T actual, string? message = null)
    {
        if (!EqualityComparer<T>.Default.Equals(expected, actual))
            throw new AssertionException($"{message}{(message is null ? "" : ": ")}expected <{expected}> but was <{actual}>.");
    }

    /// <summary>Floating-point comparison with an absolute tolerance.</summary>
    public static void Near(float expected, float actual, float tolerance = 0.01f, string? message = null)
    {
        if (MathF.Abs(expected - actual) > tolerance)
            throw new AssertionException($"{message}{(message is null ? "" : ": ")}expected {expected} ± {tolerance} but was {actual}.");
    }

    public static void Null(object? value) => True(value is null, $"Expected null but was <{value}>.");
    public static void NotNull(object? value) => True(value is not null, "Expected a non-null value.");

    public static void Contains(string expectedSubstring, string actual) =>
        True(actual.Contains(expectedSubstring, StringComparison.Ordinal),
            $"Expected text to contain \"{expectedSubstring}\" but was:\n{actual}");

    public static void DoesNotContain(string unexpected, string actual) =>
        True(!actual.Contains(unexpected, StringComparison.Ordinal),
            $"Expected text NOT to contain \"{unexpected}\" but was:\n{actual}");

    public static TException Throws<TException>(Action action) where TException : Exception
    {
        try
        {
            action();
        }
        catch (TException ex)
        {
            return ex;
        }
        catch (Exception ex)
        {
            throw new AssertionException($"Expected {typeof(TException).Name} but got {ex.GetType().Name}: {ex.Message}");
        }
        throw new AssertionException($"Expected {typeof(TException).Name} but nothing was thrown.");
    }
}

/// <summary>
/// Reflection-based test runner: finds every [Test] method in this assembly, runs each on a
/// fresh instance of its class (calling Dispose afterwards if implemented), and reports results.
/// An optional command-line argument filters tests by substring.
/// </summary>
public static class TestRunner
{
    public static int Main(string[] args)
    {
        var filter = args.FirstOrDefault();
        var tests = Assembly.GetExecutingAssembly().GetTypes()
            .Where(t => t.IsClass && !t.IsAbstract)
            .SelectMany(t => t.GetMethods(BindingFlags.Public | BindingFlags.Instance)
                .Where(m => m.GetCustomAttribute<TestAttribute>() is not null)
                .Select(m => (Type: t, Method: m)))
            .Where(x => filter is null || $"{x.Type.Name}.{x.Method.Name}".Contains(filter, StringComparison.OrdinalIgnoreCase))
            .OrderBy(x => x.Type.Name).ThenBy(x => x.Method.Name)
            .ToList();

        var failures = new List<string>();
        var sw = Stopwatch.StartNew();
        foreach (var (type, method) in tests)
        {
            var name = $"{type.Name}.{method.Name}";
            var instance = Activator.CreateInstance(type)!;
            try
            {
                method.Invoke(instance, null);
                Console.WriteLine($"  PASS  {name}");
            }
            catch (TargetInvocationException tie) when (tie.InnerException is { } inner)
            {
                Console.WriteLine($"  FAIL  {name}\n        {inner.GetType().Name}: {inner.Message}");
                failures.Add(name);
            }
            finally
            {
                (instance as IDisposable)?.Dispose();
            }
        }

        Console.WriteLine();
        Console.WriteLine($"{tests.Count - failures.Count} passed, {failures.Count} failed, {tests.Count} total ({sw.ElapsedMilliseconds} ms)");
        return failures.Count == 0 && tests.Count > 0 ? 0 : 1;
    }
}
