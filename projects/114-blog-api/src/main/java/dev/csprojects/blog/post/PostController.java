package dev.csprojects.blog.post;

import dev.csprojects.blog.paging.CursorPage;
import dev.csprojects.blog.paging.OffsetPage;
import dev.csprojects.blog.paging.PageRequest;
import dev.csprojects.blog.post.PostDtos.PostRequest;
import dev.csprojects.blog.post.PostDtos.PostSummary;
import dev.csprojects.blog.post.PostDtos.PostView;
import dev.csprojects.blog.security.AuthUser;
import jakarta.validation.Valid;
import java.net.URI;
import java.util.Optional;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api")
public class PostController {
    private final PostService posts;

    public PostController(PostService posts) {
        this.posts = posts;
    }

    @GetMapping("/posts")
    public CursorPage<PostSummary> feed(@RequestParam(required = false) String author,
                                        @RequestParam(required = false) String tag,
                                        @RequestParam(required = false) String q,
                                        @RequestParam(required = false) String cursor,
                                        @RequestParam(defaultValue = "20") int limit) {
        CursorPage<Post> page = posts.feed(new PostFilter(author, tag, q), cursor, limit);
        return new CursorPage<>(page.items().stream().map(PostSummary::of).toList(), page.nextCursor());
    }

    /** The caller's own posts, drafts included. */
    @GetMapping("/me/posts")
    public OffsetPage<PostSummary> own(AuthUser caller,
                                       @RequestParam(defaultValue = "1") int page,
                                       @RequestParam(defaultValue = "20") int size) {
        PageRequest request = new PageRequest(page, size);
        OffsetPage<Post> result = posts.ownPosts(caller, request);
        return OffsetPage.of(result.items().stream().map(PostSummary::of).toList(), request, result.totalItems());
    }

    /** Spring compares the ETag with If-None-Match and answers 304 by itself. */
    @GetMapping("/posts/{slug}")
    public ResponseEntity<PostView> get(Optional<AuthUser> caller, @PathVariable String slug) {
        Post post = posts.get(caller, slug);
        return ResponseEntity.ok().eTag(post.etag()).body(PostView.of(post));
    }

    @PostMapping("/posts")
    public ResponseEntity<PostView> create(AuthUser caller, @Valid @RequestBody PostRequest request) {
        Post post = posts.create(caller, request);
        return ResponseEntity.created(URI.create("/api/posts/" + post.slug())).eTag(post.etag())
                .body(PostView.of(post));
    }

    @PutMapping("/posts/{slug}")
    public ResponseEntity<PostView> update(AuthUser caller, @PathVariable String slug,
                                           @RequestHeader(name = HttpHeaders.IF_MATCH, required = false) String ifMatch,
                                           @Valid @RequestBody PostRequest request) {
        Post post = posts.update(caller, slug, request, ifMatch);
        return ResponseEntity.ok().eTag(post.etag()).body(PostView.of(post));
    }

    @DeleteMapping("/posts/{slug}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(AuthUser caller, @PathVariable String slug) {
        posts.delete(caller, slug);
    }
}
