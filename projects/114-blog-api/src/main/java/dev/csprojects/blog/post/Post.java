package dev.csprojects.blog.post;

import dev.csprojects.blog.security.AuthUser;
import java.time.Instant;
import java.util.List;
import java.util.Optional;

/** {@code version} grows by one on each update. {@code publishedAt} is null until first published. */
public record Post(long id, long authorId, String author, String slug, String title, String body,
                   PostStatus status, long version, Instant createdAt, Instant updatedAt,
                   Instant publishedAt, List<String> tags) {

    public boolean isVisibleTo(Optional<AuthUser> reader) {
        return status == PostStatus.PUBLISHED || reader.filter(this::isManagedBy).isPresent();
    }

    public boolean isManagedBy(AuthUser user) {
        return user.isAdmin() || user.id() == authorId;
    }

    /**
     * Entity tag. The id is included because a slug can be reused after a delete, and version 1 of
     * the new post must not match version 1 of the old one.
     */
    public String etag() {
        return "\"" + id + "-" + version + "\"";
    }

    Post withTags(List<String> newTags) {
        return new Post(id, authorId, author, slug, title, body, status, version,
                createdAt, updatedAt, publishedAt, newTags);
    }
}
