package dev.csprojects.blog.comment;

import java.time.Instant;

/** {@code postAuthorId} is joined in because a post's author may moderate its comments. */
public record Comment(long id, long postAuthorId, long authorId, String author, String body,
                      Instant createdAt, Instant updatedAt) {
}
