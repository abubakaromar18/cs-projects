package dev.csprojects.blog.paging;

import dev.csprojects.blog.error.ApiException;

/** Validated page number and size. */
public record PageRequest(int page, int size) {
    public static final int MAX_SIZE = 100;

    public PageRequest {
        if (page < 1) {
            throw ApiException.badRequest("Parameter 'page' must be 1 or more.");
        }
        checkSize("size", size);
    }

    public long offset() {
        return (page - 1L) * size;
    }

    /** Without an upper bound, one request could load the whole table into memory. */
    public static int checkSize(String name, int size) {
        if (size < 1 || size > MAX_SIZE) {
            throw ApiException.badRequest("Parameter '" + name + "' must be between 1 and " + MAX_SIZE + ".");
        }
        return size;
    }
}
