package dev.csprojects.blog.post;

import dev.csprojects.blog.error.ApiException;
import dev.csprojects.blog.paging.Cursor;
import dev.csprojects.blog.paging.CursorPage;
import dev.csprojects.blog.paging.OffsetPage;
import dev.csprojects.blog.paging.PageRequest;
import dev.csprojects.blog.post.PostDtos.PostRequest;
import dev.csprojects.blog.security.AuthUser;
import java.time.Clock;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.TreeSet;
import java.util.concurrent.ThreadLocalRandom;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class PostService {
    private static final int MAX_TAGS = 10;

    private final PostRepository posts;
    private final Clock clock;

    public PostService(PostRepository posts, Clock clock) {
        this.posts = posts;
        this.clock = clock;
    }

    public CursorPage<Post> feed(PostFilter filter, String cursor, int limit) {
        PageRequest.checkSize("limit", limit);
        Cursor after = cursor == null ? null : Cursor.decode(cursor);
        return CursorPage.of(posts.feed(filter, after, limit + 1), limit,
                post -> new Cursor(post.publishedAt(), post.id()));
    }

    public OffsetPage<Post> ownPosts(AuthUser author, PageRequest page) {
        return OffsetPage.of(posts.findByAuthor(author.id(), page), page, posts.countByAuthor(author.id()));
    }

    /** Someone else's draft is reported as missing: a 403 would confirm that it exists. */
    public Post get(Optional<AuthUser> reader, String slug) {
        return posts.findBySlug(slug).filter(post -> post.isVisibleTo(reader))
                .orElseThrow(() -> ApiException.notFound("There is no such post."));
    }

    @Transactional
    public Post create(AuthUser author, PostRequest request) {
        Instant now = now();
        PostStatus status = request.status() == null ? PostStatus.DRAFT : request.status();
        Post post = new Post(0, author.id(), author.username(), freeSlug(request.title()), request.title().strip(),
                request.body(), status, 1, now, now, status == PostStatus.PUBLISHED ? now : null,
                normaliseTags(request.tags() == null ? List.of() : request.tags()));
        posts.insert(post);
        return get(Optional.of(author), post.slug());
    }

    /**
     * Replaces a post's content. The slug stays, so links keep working after a title change, and the
     * first publication date survives unpublishing.
     *
     * @param ifMatch the If-Match header, or null if the client did not ask for the check
     */
    @Transactional
    public Post update(AuthUser editor, String slug, PostRequest request, String ifMatch) {
        Post current = managedPost(editor, slug);
        checkPrecondition(current, ifMatch);
        Instant now = now();
        PostStatus status = request.status() == null ? current.status() : request.status();
        Instant publishedAt = current.publishedAt() == null && status == PostStatus.PUBLISHED
                ? now : current.publishedAt();
        Post updated = new Post(current.id(), current.authorId(), current.author(), slug, request.title().strip(),
                request.body(), status, current.version() + 1, current.createdAt(), now, publishedAt,
                request.tags() == null ? current.tags() : normaliseTags(request.tags()));
        // The header check alone would race with an update landing between our read and our write.
        if (!posts.update(updated, current.version())) {
            throw ApiException.conflict("The post was changed by another request. Reload it and try again.");
        }
        return updated;
    }

    @Transactional
    public void delete(AuthUser editor, String slug) {
        posts.delete(managedPost(editor, slug).id());
    }

    private Post managedPost(AuthUser editor, String slug) {
        Post post = get(Optional.of(editor), slug);
        if (!post.isManagedBy(editor)) {
            throw ApiException.forbidden("Only the author can change this post.");
        }
        return post;
    }

    private static void checkPrecondition(Post current, String ifMatch) {
        if (ifMatch == null || ifMatch.strip().equals("*")) {
            return;
        }
        boolean matches = Arrays.stream(ifMatch.split(",")).anyMatch(tag -> tag.strip().equals(current.etag()));
        if (!matches) {
            throw new ApiException(HttpStatus.PRECONDITION_FAILED,
                    "The post has changed since you loaded it. Reload it and try again.");
        }
    }

    private String freeSlug(String title) {
        String base = Slugs.of(title);
        String slug = base;
        while (posts.slugExists(slug)) {
            slug = base + "-" + Integer.toString(ThreadLocalRandom.current().nextInt(36 * 36 * 36, 1 << 30), 36);
        }
        return slug; // the unique constraint still catches two simultaneous creates
    }

    private static List<String> normaliseTags(List<String> tags) {
        TreeSet<String> result = new TreeSet<>();
        for (String tag : tags) {
            String clean = tag == null ? "" : tag.strip().toLowerCase(Locale.ROOT);
            if (!clean.matches("[a-z0-9][a-z0-9+#.-]{0,29}")) {
                throw ApiException.badRequest(
                        "Tags must be 1 to 30 characters: letters, digits and + # . - (starting with a letter or digit).");
            }
            result.add(clean);
        }
        if (result.size() > MAX_TAGS) {
            throw ApiException.badRequest("A post can have at most " + MAX_TAGS + " tags.");
        }
        return List.copyOf(result);
    }

    private Instant now() {
        return clock.instant().truncatedTo(ChronoUnit.MICROS); // the database's precision
    }
}
