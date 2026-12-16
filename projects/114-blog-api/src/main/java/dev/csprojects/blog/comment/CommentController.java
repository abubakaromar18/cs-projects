package dev.csprojects.blog.comment;

import dev.csprojects.blog.comment.CommentDtos.CommentRequest;
import dev.csprojects.blog.comment.CommentDtos.CommentView;
import dev.csprojects.blog.paging.OffsetPage;
import dev.csprojects.blog.paging.PageRequest;
import dev.csprojects.blog.security.AuthUser;
import jakarta.validation.Valid;
import java.util.Optional;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api")
public class CommentController {
    private final CommentService comments;

    public CommentController(CommentService comments) {
        this.comments = comments;
    }

    @GetMapping("/posts/{slug}/comments")
    public OffsetPage<CommentView> list(Optional<AuthUser> caller, @PathVariable String slug,
                                        @RequestParam(defaultValue = "1") int page,
                                        @RequestParam(defaultValue = "20") int size) {
        PageRequest request = new PageRequest(page, size);
        OffsetPage<Comment> result = comments.list(caller, slug, request);
        return OffsetPage.of(result.items().stream().map(CommentView::of).toList(), request, result.totalItems());
    }

    @PostMapping("/posts/{slug}/comments")
    @ResponseStatus(HttpStatus.CREATED)
    public CommentView add(AuthUser caller, @PathVariable String slug, @Valid @RequestBody CommentRequest request) {
        return CommentView.of(comments.add(caller, slug, request.body()));
    }

    @PutMapping("/comments/{id}")
    public CommentView edit(AuthUser caller, @PathVariable long id, @Valid @RequestBody CommentRequest request) {
        return CommentView.of(comments.edit(caller, id, request.body()));
    }

    @DeleteMapping("/comments/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(AuthUser caller, @PathVariable long id) {
        comments.delete(caller, id);
    }
}
