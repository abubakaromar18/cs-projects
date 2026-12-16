package dev.csprojects.blog.paging;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import dev.csprojects.blog.error.ApiException;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Base64;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.junit.jupiter.api.Test;

class CursorTest {
    @Test
    void keepsMicroseconds() {
        Cursor cursor = new Cursor(Instant.parse("2026-03-04T05:06:07.123456Z"), 42);
        assertEquals(cursor, Cursor.decode(cursor.encode()));
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "1", "1:", ":1", "a:b", "1:2:3", "-1:1", "9223372036854775807:1",
            "99999999999999999999:1"})
    void rejectsMalformedContent(String raw) {
        String encoded = Base64.getUrlEncoder().encodeToString(raw.getBytes(StandardCharsets.UTF_8));
        assertThrows(ApiException.class, () -> Cursor.decode(encoded));
    }

    @Test
    void rejectsBadBase64() {
        assertThrows(ApiException.class, () -> Cursor.decode("***"));
    }
}
