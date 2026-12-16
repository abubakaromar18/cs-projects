package dev.csprojects.blog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class AuthApiTest extends ApiTestSupport {

    private Reply refresh(String token) {
        return call("POST", "/api/auth/refresh", null, Map.of("refreshToken", token));
    }

    @Test
    void registersLogsInAndReadsProfile() {
        Reply created = call("POST", "/api/auth/register", null, Map.of("username", "Ada", "password", PASSWORD))
                .expect(201);
        assertEquals("ada", created.text("username"));
        assertFalse(created.body().toString().toLowerCase().contains("password"));

        Reply tokens = login("ADA");
        assertEquals("no-store", tokens.header("Cache-Control"));
        assertEquals(900, tokens.body().path("expiresIn").asInt());
        Reply me = get("/api/me", tokens.text("accessToken")).expect(200);
        assertEquals("ada", me.text("username"));
        assertEquals("USER", me.text("role"));
        assertEquals("2026-01-01T12:00:00Z", me.text("createdAt"));
    }

    @Test
    void rejectsTakenUsernamesIgnoringCase() {
        newUser("ada");
        call("POST", "/api/auth/register", null, Map.of("username", "ADA", "password", PASSWORD)).expect(409);
    }

    @Test
    void reportsEveryInvalidField() {
        Reply reply = call("POST", "/api/auth/register", null, Map.of("username", "a!", "password", "short"))
                .expect(400);
        assertTrue(reply.header("Content-Type").startsWith("application/problem+json"));
        assertEquals("must be 10 to 128 characters", reply.body().at("/errors/password").asText());
        assertTrue(reply.body().at("/errors/username").asText().startsWith("must be 3 to 30"));
        Reply empty = call("POST", "/api/auth/register", null, "{}").expect(400);
        assertEquals("is required", empty.body().at("/errors/password").asText());
    }

    @Test
    void wrongPasswordAndUnknownUserLookTheSame() {
        newUser("ada");
        Reply wrong = call("POST", "/api/auth/login", null, Map.of("username", "ada", "password", "nope")).expect(401);
        Reply unknown = call("POST", "/api/auth/login", null, Map.of("username", "bob", "password", "nope")).expect(401);
        assertEquals(wrong.body(), unknown.body());
        assertEquals("Bearer", wrong.header("WWW-Authenticate"));
    }

    @Test
    void protectedEndpointsNeedAValidToken() {
        String token = newUser("ada");
        get("/api/me", null).expect(401);
        get("/api/me", "not.a.token").expect(401);
        get("/api/me", token + "x").expect(401);
        call("GET", "/api/me", null, null, "Authorization", "Basic YTpi").expect(401);

        clock.advance(Duration.ofMinutes(15));
        get("/api/me", token).expect(401);
    }

    @Test
    void anonymousWriteIsRejectedBeforeItsBodyIsValidated() {
        call("POST", "/api/posts", null, "{}").expect(401);
    }

    @Test
    void refreshRotatesTheToken() {
        newUser("ada");
        String first = login("ada").text("refreshToken");
        clock.advance(Duration.ofHours(1));
        Reply renewed = refresh(first).expect(200);
        assertNotEquals(first, renewed.text("refreshToken"));
        get("/api/me", renewed.text("accessToken")).expect(200);
        refresh(renewed.text("refreshToken")).expect(200);
    }

    @Test
    void reusingARefreshTokenRevokesItsWholeSessionButNotOthers() {
        newUser("ada");
        String stolen = login("ada").text("refreshToken");
        String otherSession = login("ada").text("refreshToken");
        String successor = refresh(stolen).expect(200).text("refreshToken");

        refresh(stolen).expect(401);
        refresh(successor).expect(401); // fails if the revocation was rolled back with the exception
        refresh(otherSession).expect(200);
    }

    @Test
    void refreshTokensExpireAndCanBeLoggedOut() {
        newUser("ada");
        String token = login("ada").text("refreshToken");
        call("POST", "/api/auth/logout", null, Map.of("refreshToken", token)).expect(204);
        call("POST", "/api/auth/logout", null, Map.of("refreshToken", token)).expect(204);
        refresh(token).expect(401);

        String old = login("ada").text("refreshToken");
        clock.advance(Duration.ofDays(14));
        refresh(old).expect(401);
        refresh("made-up").expect(401);
    }

    @Test
    void storesOnlyHashes() {
        newUser("ada");
        String token = login("ada").text("refreshToken");
        List<String> stored = jdbc.queryForList("select token_hash from refresh_tokens", String.class);
        assertFalse(stored.contains(token));
        String hash = jdbc.queryForObject("select password_hash from users", String.class);
        assertTrue(hash.startsWith("pbkdf2-sha256$"));
    }

    @Test
    void adminBootstrapIsIdempotentAndNeverPromotesExistingUsers() {
        newAdmin();
        newAdmin();
        newUser("ada");
        assertThrows(IllegalStateException.class, () -> auth.ensureAdmin("Ada", PASSWORD));
    }
}
