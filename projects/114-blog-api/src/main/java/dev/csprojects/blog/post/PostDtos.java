package dev.csprojects.blog.post;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.time.Instant;
import java.util.List;

/** Request and response bodies of the post endpoints. */
public final class PostDtos {
    private static final int EXCERPT_LENGTH = 200;

    private PostDtos() {
    }

    /** On create, a missing status means DRAFT. On update, missing status or tags are left unchanged. */
    public record PostRequest(
            @NotBlank(message = "is required") @Size(max = 200, message = "must be at most 200 characters")
            String title,
            @NotBlank(message = "is required") @Size(max = 50_000, message = "must be at most 50000 characters")
            String body,
            List<String> tags,
            PostStatus status) {
    }

    public record PostView(String slug, String title, String body, String author, PostStatus status,
                           List<String> tags, long version, Instant createdAt, Instant updatedAt,
                           Instant publishedAt) {
        static PostView of(Post post) {
            return new PostView(post.slug(), post.title(), post.body(), post.author(), post.status(), post.tags(),
                    post.version(), post.createdAt(), post.updatedAt(), post.publishedAt());
        }
    }

    /** List entry: an excerpt instead of the whole body. */
    public record PostSummary(String slug, String title, String excerpt, String author, PostStatus status,
                              List<String> tags, Instant publishedAt) {
        static PostSummary of(Post post) {
            return new PostSummary(post.slug(), post.title(), excerptOf(post.body()), post.author(), post.status(),
                    post.tags(), post.publishedAt());
        }
    }

    static String excerptOf(String body) {
        String text = body.strip().replaceAll("\\s+", " ");
        if (text.codePointCount(0, text.length()) <= EXCERPT_LENGTH) {
            return text;
        }
        // Counted in code points so that an emoji is never cut in half.
        return text.substring(0, text.offsetByCodePoints(0, EXCERPT_LENGTH)).stripTrailing() + "…";
    }
}
