package dev.csprojects.blog;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.fasterxml.jackson.databind.JsonNode;
import java.net.URI;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;
import org.springframework.test.web.servlet.request.MockMvcRequestBuilders;

/** A small HTTP client for the API tests. Every test starts with an empty database. */
abstract class ApiTestSupport extends TestApp {
    static final String PASSWORD = "correct horse battery";

    record Reply(int status, JsonNode body, MockHttpServletResponse raw) {
        Reply expect(int expected) {
            assertEquals(expected, status, () -> "body: " + body);
            return this;
        }

        String text(String field) {
            return body.path(field).asText();
        }

        String header(String name) {
            return raw.getHeader(name);
        }
    }

    @BeforeEach
    void reset() {
        jdbc.update("delete from users"); // cascades to everything else
        clock.reset();
    }

    /** {@code headers} are name, value pairs. A String body is sent as is; anything else as JSON. */
    Reply call(String method, String path, String token, Object body, String... headers) {
        try {
            MockHttpServletRequestBuilder request =
                    MockMvcRequestBuilders.request(HttpMethod.valueOf(method), URI.create(path));
            if (token != null) {
                request.header("Authorization", "Bearer " + token);
            }
            for (int i = 0; i < headers.length; i += 2) {
                request.header(headers[i], headers[i + 1]);
            }
            if (body != null) {
                request.contentType(MediaType.APPLICATION_JSON)
                        .content(body instanceof String s ? s : json.writeValueAsString(body));
            }
            MockHttpServletResponse response = mvc.perform(request).andReturn().getResponse();
            byte[] content = response.getContentAsByteArray();
            return new Reply(response.getStatus(),
                    content.length == 0 ? json.createObjectNode() : json.readTree(content), response);
        } catch (Exception e) {
            throw new AssertionError(method + " " + path + " failed", e);
        }
    }

    Reply get(String path, String token) {
        return call("GET", path, token, null);
    }

    /** Logs in and returns the token pair. */
    Reply login(String username) {
        return call("POST", "/api/auth/login", null, Map.of("username", username, "password", PASSWORD)).expect(200);
    }

    /** Registers a user and returns an access token. */
    String newUser(String username) {
        call("POST", "/api/auth/register", null, Map.of("username", username, "password", PASSWORD)).expect(201);
        return login(username).text("accessToken");
    }

    String newAdmin() {
        auth.ensureAdmin("root", PASSWORD);
        return login("root").text("accessToken");
    }

    /** Creates a post and returns its slug. */
    String newPost(String token, String title, String status, String... tags) {
        return call("POST", "/api/posts", token, Map.of("title", title, "body", "Body of " + title,
                "status", status, "tags", List.of(tags))).expect(201).text("slug");
    }

    static List<String> pluck(JsonNode items, String field) {
        return items.findValuesAsText(field);
    }
}
