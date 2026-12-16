package dev.csprojects.blog.paging;

import dev.csprojects.blog.error.ApiException;
import java.nio.charset.StandardCharsets;
import java.time.DateTimeException;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Base64;

/**
 * A position in the post feed: the sort key of the last row already seen. The id breaks ties
 * between posts published in the same microsecond, making the order total.
 *
 * <p>Clients receive it base64url-encoded and should treat it as opaque. It is not signed, since it
 * grants nothing: forging one only starts the same public feed somewhere else.
 */
public record Cursor(Instant publishedAt, long id) {

    public String encode() {
        String raw = ChronoUnit.MICROS.between(Instant.EPOCH, publishedAt) + ":" + id;
        return Base64.getUrlEncoder().withoutPadding().encodeToString(raw.getBytes(StandardCharsets.US_ASCII));
    }

    public static Cursor decode(String text) {
        try {
            String raw = new String(Base64.getUrlDecoder().decode(text), StandardCharsets.US_ASCII);
            String[] parts = raw.split(":", -1);
            if (parts.length != 2) {
                throw new IllegalArgumentException("expected two parts");
            }
            Instant at = Instant.EPOCH.plus(Long.parseLong(parts[0]), ChronoUnit.MICROS);
            // Microseconds in a long reach past year 290000, which databases cannot represent.
            if (at.isBefore(Instant.EPOCH) || at.isAfter(Instant.parse("9999-12-31T00:00:00Z"))) {
                throw new IllegalArgumentException("out of range");
            }
            return new Cursor(at, Long.parseLong(parts[1]));
        } catch (IllegalArgumentException | DateTimeException | ArithmeticException e) {
            throw ApiException.badRequest("The cursor is not valid.");
        }
    }
}
