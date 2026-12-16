package dev.csprojects.blog.comment;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.time.Instant;

/** Request and response bodies of the comment endpoints. */
public final class CommentDtos {
    private CommentDtos() {
    }

    public record CommentRequest(
            @NotBlank(message = "is required") @Size(max = 2000, message = "must be at most 2000 characters")
            String body) {
    }

    public record CommentView(long id, String author, String body, Instant createdAt, Instant updatedAt) {
        static CommentView of(Comment c) {
            return new CommentView(c.id(), c.author(), c.body(), c.createdAt(), c.updatedAt());
        }
    }
}
