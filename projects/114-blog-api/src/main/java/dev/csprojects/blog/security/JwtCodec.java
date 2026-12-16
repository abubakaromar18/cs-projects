package dev.csprojects.blog.security;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Map;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/**
 * Issues and verifies HS256 JSON Web Tokens (RFC 7519, RFC 7515):
 * {@code base64url(header) . base64url(payload) . base64url(HMAC-SHA256(key, first two parts))}.
 *
 * <p>The payload is signed, not encrypted. Anyone can read it, so nothing secret goes in it.
 */
public final class JwtCodec {
    private static final Base64.Encoder ENCODER = Base64.getUrlEncoder().withoutPadding();
    private static final Base64.Decoder DECODER = Base64.getUrlDecoder();

    private final SecretKeySpec key;
    private final String issuer;
    private final ObjectMapper json;
    private final Clock clock;

    public JwtCodec(byte[] secret, String issuer, ObjectMapper json, Clock clock) {
        // RFC 7518 section 3.2: the key must be at least as long as the hash output.
        if (secret.length < 32) {
            throw new IllegalArgumentException("The JWT secret must be at least 32 bytes");
        }
        this.key = new SecretKeySpec(secret, "HmacSHA256");
        this.issuer = issuer;
        this.json = json;
        this.clock = clock;
    }

    public String issue(AuthUser user, Duration lifetime) {
        Instant now = clock.instant();
        Map<String, Object> claims = new LinkedHashMap<>();
        claims.put("iss", issuer);
        claims.put("sub", Long.toString(user.id()));
        claims.put("name", user.username());
        claims.put("role", user.role().name());
        claims.put("iat", now.getEpochSecond());
        claims.put("exp", now.plus(lifetime).getEpochSecond());
        String signingInput = encode(Map.of("alg", "HS256")) + "." + encode(claims);
        return signingInput + "." + sign(signingInput);
    }

    /** @throws InvalidTokenException if the token is malformed, forged, expired or from another issuer */
    public AuthUser verify(String token) {
        String[] parts = token.split("\\.", -1);
        if (parts.length != 3) {
            throw new InvalidTokenException("malformed token");
        }
        // The signature is checked before anything inside the token is parsed or trusted. The
        // comparison takes constant time, so response times reveal nothing about a correct prefix.
        byte[] expected = sign(parts[0] + "." + parts[1]).getBytes(StandardCharsets.US_ASCII);
        if (!MessageDigest.isEqual(expected, parts[2].getBytes(StandardCharsets.UTF_8))) {
            throw new InvalidTokenException("bad signature");
        }
        // The algorithm is fixed by the server. Letting the header choose it is what made the
        // classic "alg: none" and RS256-to-HS256 forgeries possible.
        if (!"HS256".equals(decode(parts[0]).path("alg").asText())) {
            throw new InvalidTokenException("unexpected algorithm");
        }
        JsonNode claims = decode(parts[1]);
        if (!issuer.equals(claims.path("iss").asText())) {
            throw new InvalidTokenException("unexpected issuer");
        }
        if (!claims.path("exp").isIntegralNumber()
                || clock.instant().getEpochSecond() >= claims.path("exp").asLong()) {
            throw new InvalidTokenException("token expired");
        }
        try {
            return new AuthUser(Long.parseLong(claims.path("sub").asText()),
                    claims.path("name").asText(), Role.valueOf(claims.path("role").asText()));
        } catch (IllegalArgumentException e) {
            throw new InvalidTokenException("bad claims");
        }
    }

    String sign(String signingInput) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256"); // Mac is stateful, so one per call
            mac.init(key);
            return ENCODER.encodeToString(mac.doFinal(signingInput.getBytes(StandardCharsets.UTF_8)));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("HmacSHA256 is required in every JRE", e);
        }
    }

    private String encode(Map<String, Object> part) {
        try {
            return ENCODER.encodeToString(json.writeValueAsBytes(part));
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
    }

    private JsonNode decode(String part) {
        try {
            return json.readTree(DECODER.decode(part));
        } catch (IllegalArgumentException | IOException e) {
            throw new InvalidTokenException("malformed token");
        }
    }

    public static final class InvalidTokenException extends RuntimeException {
        InvalidTokenException(String message) {
            super(message);
        }
    }
}
