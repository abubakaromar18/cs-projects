package dev.csprojects.blog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class PostApiTest extends ApiTestSupport {

    private static Map<String, Object> content(String title) {
        return Map.of("title", title, "body", "New body");
    }

    private List<String> feedTitles(String query) {
        return pluck(get("/api/posts" + query, null).expect(200).body().path("items"), "title");
    }

    @Test
    void createsAndReadsAPost() {
        String ada = newUser("ada");
        Reply created = call("POST", "/api/posts", ada, Map.of("title", " Crème brûlée: 101! ", "body", "Süß 🍮",
                "status", "PUBLISHED", "tags", List.of("Food", "food", "c++"))).expect(201);
        assertEquals("/api/posts/creme-brulee-101", created.header("Location"));

        Reply read = get("/api/posts/creme-brulee-101", null).expect(200);
        assertEquals("Crème brûlée: 101!", read.text("title"));
        assertEquals("Süß 🍮", read.text("body"));
        assertEquals("ada", read.text("author"));
        assertEquals("[\"c++\",\"food\"]", read.body().path("tags").toString());
        assertEquals("2026-01-01T12:00:00Z", read.text("publishedAt"));
    }

    @Test
    void validatesInput() {
        String ada = newUser("ada");
        Reply blank = call("POST", "/api/posts", ada, Map.of("title", " ")).expect(400);
        assertEquals("is required", blank.body().at("/errors/title").asText());
        assertEquals("is required", blank.body().at("/errors/body").asText());
        call("POST", "/api/posts", ada, "{oops").expect(400);
        call("POST", "/api/posts", ada, Map.of("title", "t", "body", "b", "status", "SECRET")).expect(400);
        call("POST", "/api/posts", ada, Map.of("title", "t", "body", "b", "tags", List.of("no spaces"))).expect(400);
        call("POST", "/api/posts", ada, "{\"title\":\"t\",\"body\":\"b\",\"tags\":[null]}").expect(400);
        get("/api/posts?limit=0", null).expect(400);
        get("/api/posts?limit=101", null).expect(400);
        get("/api/posts?limit=ten", null).expect(400);
        get("/api/posts?cursor=garbage", null).expect(400);
        get("/api/me/posts?page=0", ada).expect(400);
    }

    @Test
    void draftsAreHiddenFromEveryoneElse() {
        String ada = newUser("ada");
        String bob = newUser("bob");
        String slug = newPost(ada, "Secret plans", "DRAFT");
        get("/api/posts/" + slug, ada).expect(200);
        get("/api/posts/" + slug, newAdmin()).expect(200);
        get("/api/posts/" + slug, null).expect(404);
        get("/api/posts/" + slug, bob).expect(404);
        // 404 rather than 403, which would confirm that the draft exists.
        call("PUT", "/api/posts/" + slug, bob, content("x")).expect(404);
        call("DELETE", "/api/posts/" + slug, bob, null).expect(404);
        assertEquals(List.of(), feedTitles(""));
        assertEquals(1, get("/api/me/posts", ada).body().path("totalItems").asInt());
        assertEquals(0, get("/api/me/posts", bob).body().path("totalItems").asInt());
    }

    @Test
    void onlyTheAuthorOrAnAdminMayChangeAPost() {
        String slug = newPost(newUser("ada"), "Mine", "PUBLISHED");
        String bob = newUser("bob");
        call("PUT", "/api/posts/" + slug, bob, content("Hijacked")).expect(403);
        call("DELETE", "/api/posts/" + slug, bob, null).expect(403);
        call("DELETE", "/api/posts/" + slug, null, null).expect(401);
        call("DELETE", "/api/posts/" + slug, newAdmin(), null).expect(204);
        get("/api/posts/" + slug, null).expect(404);
    }

    @Test
    void updateKeepsSlugTagsAndFirstPublicationDate() {
        String ada = newUser("ada");
        String path = "/api/posts/" + newPost(ada, "First title", "PUBLISHED", "java");
        clock.advance(Duration.ofMinutes(5));
        Reply updated = call("PUT", path, ada, Map.of("title", "Second", "body", "b", "status", "DRAFT")).expect(200);
        assertEquals("first-title", updated.text("slug"));
        assertEquals("[\"java\"]", updated.body().path("tags").toString());
        assertEquals("2026-01-01T12:05:00Z", updated.text("updatedAt"));
        get(path, null).expect(404);

        call("PUT", path, ada, Map.of("title", "Second", "body", "b", "status", "PUBLISHED", "tags", List.of()))
                .expect(200);
        Reply read = get(path, null).expect(200);
        assertEquals("2026-01-01T12:00:00Z", read.text("publishedAt"));
        assertEquals("[]", read.body().path("tags").toString());
        assertEquals(3, read.body().path("version").asInt());
    }

    @Test
    void ifMatchPreventsLostUpdates() {
        String ada = newUser("ada");
        String path = "/api/posts/" + newPost(ada, "Shared", "PUBLISHED");
        String etag = get(path, null).header("ETag");
        call("PUT", path, ada, content("Tab one"), "If-Match", etag).expect(200);
        call("PUT", path, ada, content("Tab two"), "If-Match", etag).expect(412);
        assertEquals("Tab one", get(path, null).text("title"));
        call("PUT", path, ada, content("Forced"), "If-Match", "*").expect(200);
    }

    @Test
    void ifNoneMatchSavesTheDownload() {
        String ada = newUser("ada");
        String path = "/api/posts/" + newPost(ada, "Cached", "PUBLISHED");
        String etag = get(path, null).header("ETag");
        Reply unchanged = call("GET", path, null, null, "If-None-Match", etag).expect(304);
        assertEquals(0, unchanged.raw().getContentAsByteArray().length);
        call("PUT", path, ada, content("Changed")).expect(200);
        call("GET", path, null, null, "If-None-Match", etag).expect(200);
    }

    @Test
    void reusedSlugGetsADifferentEtag() {
        String ada = newUser("ada");
        String path = "/api/posts/" + newPost(ada, "Phoenix", "PUBLISHED");
        String etag = get(path, null).header("ETag");
        call("DELETE", path, ada, null).expect(204);
        newPost(ada, "Phoenix", "PUBLISHED");
        assertNotEquals(etag, get(path, null).header("ETag"));
    }

    @Test
    void clashingTitlesGetDistinctSlugs() {
        String ada = newUser("ada");
        assertEquals("hello", newPost(ada, "Hello", "PUBLISHED"));
        assertTrue(newPost(ada, "Hello!", "PUBLISHED").matches("hello-[a-z0-9]+"));
    }

    @Test
    void cursorPagingSeesEveryPostOnceDespiteTiesAndNewPosts() {
        String ada = newUser("ada");
        List<String> expected = new ArrayList<>();
        for (int i = 0; i < 11; i++) {
            expected.add(0, "Post " + i);
            newPost(ada, "Post " + i, "PUBLISHED");
            if (i % 4 == 3) {
                clock.advance(Duration.ofSeconds(1)); // so groups of four share a timestamp
            }
        }
        List<String> seen = new ArrayList<>();
        String cursor = null;
        do {
            Reply page = get("/api/posts?limit=3" + (cursor == null ? "" : "&cursor=" + cursor), null).expect(200);
            seen.addAll(pluck(page.body().path("items"), "title"));
            cursor = page.body().path("nextCursor").isNull() ? null : page.text("nextCursor");
            clock.advance(Duration.ofSeconds(1));
            newPost(ada, "Interloper", "PUBLISHED"); // OFFSET paging would now repeat rows
        } while (cursor != null);
        assertEquals(expected, seen);
    }

    @Test
    void lastFullPageHasNoCursor() {
        String ada = newUser("ada");
        newPost(ada, "One", "PUBLISHED");
        newPost(ada, "Two", "PUBLISHED");
        assertTrue(get("/api/posts?limit=2", null).body().path("nextCursor").isNull());
        assertFalse(get("/api/posts?limit=1", null).body().path("nextCursor").isNull());
    }

    @Test
    void filtersCombine() {
        String ada = newUser("ada");
        String bob = newUser("bob");
        newPost(ada, "Java records", "PUBLISHED", "java");
        newPost(ada, "100% coverage", "PUBLISHED", "testing");
        newPost(bob, "Java streams", "PUBLISHED", "java", "testing");
        assertEquals(List.of("Java streams", "Java records"), feedTitles("?tag=JAVA"));
        assertEquals(List.of("Java records"), feedTitles("?tag=java&author=Ada"));
        assertEquals(List.of("Java streams"), feedTitles("?q=STREAM"));
        // Wildcards and quotes are ordinary characters.
        assertEquals(List.of("100% coverage"), feedTitles("?q=" + URLEncoder.encode("0%", StandardCharsets.UTF_8)));
        assertEquals(List.of(), feedTitles("?q=_____________________"));
        assertEquals(List.of(), feedTitles("?author=" + URLEncoder.encode("' or '1'='1", StandardCharsets.UTF_8)));
    }

    @Test
    void ownPostsUseNumberedPages() {
        String ada = newUser("ada");
        for (int i = 1; i <= 5; i++) {
            newPost(ada, "P" + i, i % 2 == 0 ? "DRAFT" : "PUBLISHED");
        }
        Reply page = get("/api/me/posts?page=2&size=2", ada).expect(200);
        assertEquals(List.of("P3", "P2"), pluck(page.body().path("items"), "title"));
        assertEquals(5, page.body().path("totalItems").asInt());
        assertEquals(3, page.body().path("totalPages").asInt());
        assertEquals(0, get("/api/me/posts?page=9", ada).expect(200).body().path("items").size());
    }
}
