package dev.csprojects.blog.security;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.fasterxml.jackson.databind.ObjectMapper;
import dev.csprojects.blog.MutableClock;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Base64;
import org.junit.jupiter.api.Test;

class JwtCodecTest {
    private static final AuthUser ADA = new AuthUser(7, "ada", Role.USER);
    private final MutableClock clock = new MutableClock();
    private final JwtCodec jwt = codec("k".repeat(32), "blog");

    private JwtCodec codec(String secret, String issuer) {
        return new JwtCodec(secret.getBytes(StandardCharsets.UTF_8), issuer, new ObjectMapper(), clock);
    }

    private static String b64(String text) {
        return Base64.getUrlEncoder().withoutPadding().encodeToString(text.getBytes(StandardCharsets.UTF_8));
    }

    private void assertRejected(String token) {
        assertThrows(JwtCodec.InvalidTokenException.class, () -> jwt.verify(token));
    }

    /** Signs arbitrary parts with the real key. */
    private String signed(String header, String payload) {
        String input = b64(header) + "." + b64(payload);
        return input + "." + jwt.sign(input);
    }

    /** The worked example in RFC 7515, appendix A.1. */
    @Test
    void matchesTheRfcTestVector() {
        byte[] key = Base64.getUrlDecoder().decode(
                "AyM1SysPpbyDfgZld3umj1qzKObwVMkoqQ-EstJQLr_T-1qS0gZH75aKtMN3Yj0iPS4hcgUuTwjAzZr1Z9CAow");
        String input = "eyJ0eXAiOiJKV1QiLA0KICJhbGciOiJIUzI1NiJ9"
                + ".eyJpc3MiOiJqb2UiLA0KICJleHAiOjEzMDA4MTkzODAsDQogImh0dHA6Ly9leGFtcGxlLmNvbS9pc19yb290Ijp0cnVlfQ";
        assertEquals("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk",
                new JwtCodec(key, "joe", new ObjectMapper(), clock).sign(input));
    }

    @Test
    void roundTripsUntilExpiry() {
        String token = jwt.issue(ADA, Duration.ofMinutes(1));
        clock.advance(Duration.ofSeconds(59));
        assertEquals(ADA, jwt.verify(token));
        clock.advance(Duration.ofSeconds(1));
        assertRejected(token);
    }

    @Test
    void rejectsTampering() {
        String[] parts = jwt.issue(ADA, Duration.ofMinutes(1)).split("\\.");
        String admin = b64("{\"iss\":\"blog\",\"sub\":\"7\",\"name\":\"ada\",\"role\":\"ADMIN\",\"exp\":99999999999}");
        assertRejected(parts[0] + "." + admin + "." + parts[2]);
        assertRejected(b64("{\"alg\":\"none\"}") + "." + admin + ".");
        assertRejected(parts[0] + "." + parts[1]);
        assertRejected("");
        assertRejected("..");
    }

    @Test
    void rejectsOtherKeysAndIssuers() {
        assertRejected(codec("x".repeat(32), "blog").issue(ADA, Duration.ofMinutes(1)));
        assertRejected(codec("k".repeat(32), "shop").issue(ADA, Duration.ofMinutes(1)));
    }

    @Test
    void rejectsBadContentEvenWhenCorrectlySigned() {
        String claims = "{\"iss\":\"blog\",\"sub\":\"7\",\"name\":\"ada\",\"role\":\"USER\",\"exp\":99999999999}";
        assertEquals(ADA, jwt.verify(signed("{\"alg\":\"HS256\"}", claims)));
        assertRejected(signed("{\"alg\":\"none\"}", claims));
        assertRejected(signed("{\"alg\":\"HS256\"}", claims.replace(",\"exp\":99999999999", "")));
        assertRejected(signed("{\"alg\":\"HS256\"}", claims.replace("USER", "KING")));
        assertRejected(signed("{\"alg\":\"HS256\"}", claims.replace("\"7\"", "\"seven\"")));
        assertRejected(signed("{\"alg\":\"HS256\"}", "not json"));
    }

    @Test
    void refusesShortKeys() {
        assertThrows(IllegalArgumentException.class, () -> codec("k".repeat(31), "blog"));
    }
}
