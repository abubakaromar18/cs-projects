package dev.csprojects.blog.paging;

import java.util.List;

/** One page of an offset-paginated list. Pages are numbered from 1. */
public record OffsetPage<T>(List<T> items, int page, int size, long totalItems, long totalPages) {

    public static <T> OffsetPage<T> of(List<T> items, PageRequest request, long totalItems) {
        long totalPages = (totalItems + request.size() - 1) / request.size();
        return new OffsetPage<>(items, request.page(), request.size(), totalItems, totalPages);
    }
}
