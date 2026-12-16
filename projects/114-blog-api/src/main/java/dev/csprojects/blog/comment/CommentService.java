package dev.csprojects.blog.comment;

import dev.csprojects.blog.error.ApiException;
import dev.csprojects.blog.paging.OffsetPage;
import dev.csprojects.blog.paging.PageRequest;
import dev.csprojects.blog.post.Post;
import dev.csprojects.blog.post.PostService;
import dev.csprojects.blog.post.PostStatus;
import dev.csprojects.blog.security.AuthUser;
import java.time.Clock;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Optional;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class CommentService {
    private final CommentRepository comments;
    private final PostService posts;
    private final Clock clock;

    public CommentService(CommentRepository comments, PostService posts, Clock clock) {
        this.comments = comments;
        this.posts = posts;
        this.clock = clock;
    }

    /** Goes through {@link PostService#get} so that comments are exactly as visible as their post. */
    public OffsetPage<Comment> list(Optional<AuthUser> reader, String slug, PageRequest page) {
        Post post = posts.get(reader, slug);
        return OffsetPage.of(comments.findByPost(post.id(), page), page, comments.countByPost(post.id()));
    }

    @Transactional
    public Comment add(AuthUser author, String slug, String body) {
        Post post = posts.get(Optional.of(author), slug);
        if (post.status() != PostStatus.PUBLISHED) {
            throw ApiException.conflict("Drafts cannot be commented on.");
        }
        return find(comments.insert(post.id(), author.id(), body.strip(), now()));
    }

    /** Only the writer may edit. Moderators can remove words but not put them in someone's mouth. */
    @Transactional
    public Comment edit(AuthUser editor, long id, String body) {
        if (find(id).authorId() != editor.id()) {
            throw ApiException.forbidden("Only the comment's author can edit it.");
        }
        comments.updateBody(id, body.strip(), now());
        return find(id);
    }

    @Transactional
    public void delete(AuthUser user, long id) {
        Comment comment = find(id);
        if (!user.isAdmin() && user.id() != comment.authorId() && user.id() != comment.postAuthorId()) {
            throw ApiException.forbidden("Only the comment's author or the post's author can delete it.");
        }
        comments.delete(id);
    }

    private Comment find(long id) {
        return comments.findById(id).orElseThrow(() -> ApiException.notFound("There is no such comment."));
    }

    private Instant now() {
        return clock.instant().truncatedTo(ChronoUnit.MICROS); // the database's precision
    }
}
