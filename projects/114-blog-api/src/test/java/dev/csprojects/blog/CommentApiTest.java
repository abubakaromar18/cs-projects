package dev.csprojects.blog;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class CommentApiTest extends ApiTestSupport {

    private Reply comment(String token, String slug, String body) {
        return call("POST", "/api/posts/" + slug + "/comments", token, Map.of("body", body));
    }

    @Test
    void listsCommentsOldestFirstInPages() {
        String ada = newUser("ada");
        String slug = newPost(ada, "Talk", "PUBLISHED");
        for (int i = 1; i <= 5; i++) {
            comment(ada, slug, "c" + i).expect(201);
        }
        Reply last = get("/api/posts/" + slug + "/comments?page=3&size=2", null).expect(200);
        assertEquals(List.of("c5"), pluck(last.body().path("items"), "body"));
        assertEquals(3, last.body().path("totalPages").asInt());
        get("/api/posts/" + slug + "/comments?size=1000", null).expect(400);
    }

    @Test
    void commentingNeedsAnAccountAPublishedPostAndText() {
        String ada = newUser("ada");
        String slug = newPost(ada, "Talk", "PUBLISHED");
        String draft = newPost(ada, "Draft", "DRAFT");
        comment(null, slug, "hi").expect(401);
        comment(ada, slug, "  ").expect(400);
        comment(ada, slug, "x".repeat(2001)).expect(400);
        comment(ada, "missing", "hi").expect(404);
        comment(ada, draft, "hi").expect(409);
        comment(newUser("bob"), draft, "hi").expect(404);
        get("/api/posts/" + draft + "/comments", null).expect(404);
    }

    @Test
    void onlyTheWriterEdits() {
        String ada = newUser("ada");
        String bob = newUser("bob");
        String path = "/api/comments/" + comment(bob, newPost(ada, "Talk", "PUBLISHED"), "frist").text("id");
        clock.advance(Duration.ofMinutes(1));
        call("PUT", path, ada, Map.of("body", "I agree with Ada")).expect(403);
        call("PUT", path, newAdmin(), Map.of("body", "edited")).expect(403);
        Reply edited = call("PUT", path, bob, Map.of("body", "first")).expect(200);
        assertEquals("first", edited.text("body"));
        assertEquals("2026-01-01T12:00:00Z", edited.text("createdAt"));
        assertEquals("2026-01-01T12:01:00Z", edited.text("updatedAt"));
    }

    @Test
    void writerPostAuthorAndAdminMayDelete() {
        String ada = newUser("ada");
        String bob = newUser("bob");
        String slug = newPost(ada, "Talk", "PUBLISHED");
        String eve = newUser("eve");
        for (String allowed : List.of(bob, ada, newAdmin())) {
            String path = "/api/comments/" + comment(bob, slug, "hello").text("id");
            call("DELETE", path, eve, null).expect(403);
            call("DELETE", path, allowed, null).expect(204);
            call("DELETE", path, allowed, null).expect(404);
        }
        call("DELETE", "/api/comments/abc", ada, null).expect(400);
    }

    @Test
    void deletingAPostDeletesItsComments() {
        String ada = newUser("ada");
        String slug = newPost(ada, "Talk", "PUBLISHED", "x");
        comment(ada, slug, "bye").expect(201);
        call("DELETE", "/api/posts/" + slug, ada, null).expect(204);
        assertEquals(0, jdbc.queryForObject("select count(*) from comments", Integer.class));
        assertEquals(0, jdbc.queryForObject("select count(*) from post_tags", Integer.class));
    }
}
