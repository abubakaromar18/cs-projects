package dev.csprojects.blog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import org.junit.jupiter.api.Test;

/** Fires identical requests at once, through real transactions on separate connections. */
class ConcurrencyTest extends ApiTestSupport {
    private static final int THREADS = 8;

    private static List<Integer> race(Callable<Integer> request) throws Exception {
        CyclicBarrier start = new CyclicBarrier(THREADS);
        List<Future<Integer>> futures = new ArrayList<>();
        try (ExecutorService pool = Executors.newFixedThreadPool(THREADS)) {
            for (int i = 0; i < THREADS; i++) {
                futures.add(pool.submit(() -> {
                    start.await();
                    return request.call();
                }));
            }
        }
        List<Integer> results = new ArrayList<>();
        for (Future<Integer> future : futures) {
            results.add(future.get());
        }
        return results;
    }

    @Test
    void aRefreshTokenIsAcceptedOnlyOnce() throws Exception {
        newUser("ada");
        String token = login("ada").text("refreshToken");
        List<Integer> statuses = race(() ->
                call("POST", "/api/auth/refresh", null, Map.of("refreshToken", token)).status());
        assertEquals(1, statuses.stream().filter(s -> s == 200).count(), statuses::toString);
    }

    @Test
    void aVersionIsOverwrittenOnlyOnce() throws Exception {
        String ada = newUser("ada");
        String path = "/api/posts/" + newPost(ada, "Contended", "PUBLISHED", "tag");
        String etag = get(path, null).header("ETag");
        List<Integer> statuses = race(() -> call("PUT", path, ada,
                Map.of("title", "t", "body", "b"), "If-Match", etag).status());
        assertEquals(1, statuses.stream().filter(s -> s == 200).count(), statuses::toString);
        assertTrue(statuses.stream().allMatch(s -> s == 200 || s == 409 || s == 412), statuses::toString);
        assertEquals(2, get(path, null).body().path("version").asInt());
    }

    @Test
    void aUsernameIsRegisteredOnlyOnce() throws Exception {
        List<Integer> statuses = race(() -> call("POST", "/api/auth/register", null,
                Map.of("username", "ada", "password", PASSWORD)).status());
        assertEquals(1, statuses.stream().filter(s -> s == 201).count(), statuses::toString);
        assertEquals(THREADS - 1, statuses.stream().filter(s -> s == 409).count(), statuses::toString);
    }
}
