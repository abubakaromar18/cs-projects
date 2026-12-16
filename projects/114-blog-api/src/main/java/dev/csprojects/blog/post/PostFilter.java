package dev.csprojects.blog.post;

/** Optional feed filters, combined with AND. Null means "any". */
public record PostFilter(String author, String tag, String query) {
}
