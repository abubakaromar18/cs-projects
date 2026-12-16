package dev.csprojects.blog.security;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.charset.StandardCharsets;
import java.util.HexFormat;
import org.junit.jupiter.api.Test;

class PasswordHasherTest {
    private final PasswordHasher hasher = new PasswordHasher(1000);

    /** PBKDF2-HMAC-SHA256 vector from RFC 7914, section 11. */
    @Test
    void matchesTheRfcTestVector() {
        byte[] hash = PasswordHasher.derive("passwd", "salt".getBytes(StandardCharsets.US_ASCII), 1, 64);
        assertEquals("55ac046e56e3089fec1691c22544b605f94185216dde0465e68b9d57c20dacbc"
                + "49ca9cccf179b645991664b39d77ef317c71b845b1e30bd509112041d3a19783", HexFormat.of().formatHex(hash));
    }

    @Test
    void verifiesAndSalts() {
        String hash = hasher.hash("pässword");
        assertTrue(hasher.matches("pässword", hash));
        assertFalse(hasher.matches("password", hash));
        assertNotEquals(hash, hasher.hash("pässword"));
    }

    @Test
    void oldHashesSurviveACostChange() {
        assertTrue(new PasswordHasher(2000).matches("secret", hasher.hash("secret")));
    }

    @Test
    void unknownFormatsNeverMatch() {
        assertFalse(hasher.matches("", ""));
        assertFalse(hasher.matches("secret", "secret"));
    }
}
