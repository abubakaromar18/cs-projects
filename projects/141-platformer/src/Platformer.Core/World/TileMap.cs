using Platformer.Core.Physics;

namespace Platformer.Core.World;

/// <summary>What occupies one cell of the grid.</summary>
public enum TileType : byte
{
    Empty,
    /// <summary>Blocks movement from every side.</summary>
    Solid,
    /// <summary>A "jump-through" platform: only blocks things falling onto it from above.</summary>
    OneWay,
    /// <summary>Does not block movement, but hurts the player on contact.</summary>
    Spike,
}

/// <summary>
/// A fixed grid of tiles stored row-major in a flat array (cache-friendly, O(1) lookup).
/// World coordinates are converted to tile coordinates by integer division by <see cref="TileSize"/>.
/// </summary>
public sealed class TileMap
{
    private readonly TileType[] _tiles;

    public int Width { get; }
    public int Height { get; }
    public int TileSize { get; }

    public float PixelWidth => Width * TileSize;
    public float PixelHeight => Height * TileSize;

    public TileMap(int width, int height, int tileSize)
    {
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(width);
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(height);
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(tileSize);
        Width = width;
        Height = height;
        TileSize = tileSize;
        _tiles = new TileType[width * height];
    }

    public bool InBounds(int tx, int ty) => tx >= 0 && tx < Width && ty >= 0 && ty < Height;

    /// <summary>
    /// Reads a tile. Out-of-bounds rules define the edges of the world:
    /// columns left/right of the map are solid walls (you cannot walk off the side),
    /// while rows above and below are empty (you can jump above the top, and fall into a pit).
    /// </summary>
    public TileType this[int tx, int ty]
    {
        get
        {
            if (tx < 0 || tx >= Width) return TileType.Solid;
            if (ty < 0 || ty >= Height) return TileType.Empty;
            return _tiles[ty * Width + tx];
        }
        set
        {
            if (!InBounds(tx, ty)) throw new ArgumentOutOfRangeException(nameof(tx), $"Tile ({tx},{ty}) is outside the map.");
            _tiles[ty * Width + tx] = value;
        }
    }

    public bool IsSolid(int tx, int ty) => this[tx, ty] == TileType.Solid;

    /// <summary>Tile index containing a world coordinate (floor division, so negatives work).</summary>
    public int ToTile(float worldCoord) => (int)MathF.Floor(worldCoord / TileSize);

    public Aabb TileBounds(int tx, int ty) => new(tx * TileSize, ty * TileSize, TileSize, TileSize);

    /// <summary>
    /// Inclusive range of tiles a box overlaps. A small epsilon is subtracted from the far
    /// edges so a box whose right edge is exactly on a tile boundary does not count the next tile.
    /// </summary>
    public (int X0, int Y0, int X1, int Y1) TilesOverlapping(in Aabb box)
    {
        const float eps = 0.001f;
        return (ToTile(box.Left), ToTile(box.Top), ToTile(box.Right - eps), ToTile(box.Bottom - eps));
    }

    /// <summary>True if any tile of the given type overlaps the box.</summary>
    public bool AnyOverlapping(in Aabb box, TileType type)
    {
        var (x0, y0, x1, y1) = TilesOverlapping(box);
        for (var ty = y0; ty <= y1; ty++)
            for (var tx = x0; tx <= x1; tx++)
                if (this[tx, ty] == type) return true;
        return false;
    }
}
