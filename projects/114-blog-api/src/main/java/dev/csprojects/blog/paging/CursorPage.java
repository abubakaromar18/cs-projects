package dev.csprojects.blog.paging;

import java.util.List;
import java.util.function.Function;

/** One page of a keyset-paginated list. {@code nextCursor} is null on the last page. */
public record CursorPage<T>(List<T> items, String nextCursor) {

    /**
     * Builds a page from a query that asked for {@code limit + 1} rows. The extra row only reveals
     * whether more exist, which avoids a COUNT query, and is not returned.
     */
    public static <T> CursorPage<T> of(List<T> rows, int limit, Function<T, Cursor> position) {
        if (rows.size() <= limit) {
            return new CursorPage<>(rows, null);
        }
        List<T> items = List.copyOf(rows.subList(0, limit));
        return new CursorPage<>(items, position.apply(items.get(limit - 1)).encode());
    }
}
