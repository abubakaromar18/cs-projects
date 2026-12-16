package dev.csprojects.blog.user;

import dev.csprojects.blog.error.ApiException;
import dev.csprojects.blog.security.AuthUser;
import dev.csprojects.blog.security.JwtCodec;
import dev.csprojects.blog.security.PasswordHasher;
import dev.csprojects.blog.security.Role;
import dev.csprojects.blog.user.AuthDtos.TokenResponse;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.time.Clock;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Base64;
import java.util.HexFormat;
import java.util.Locale;
import java.util.Optional;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Accounts and tokens. A login yields a short-lived access token (a JWT, checked without touching
 * the database) and a long-lived refresh token (random, stored hashed, usable once). Access tokens
 * cannot be revoked, which is why they are short-lived; refresh tokens can.
 */
@Service
public class AuthService {
    private final UserRepository users;
    private final RefreshTokenRepository refreshTokens;
    private final PasswordHasher passwords;
    private final JwtCodec jwt;
    private final TokenLifetimes lifetimes;
    private final Clock clock;
    private final SecureRandom random = new SecureRandom();

    public AuthService(UserRepository users, RefreshTokenRepository refreshTokens, PasswordHasher passwords,
                       JwtCodec jwt, TokenLifetimes lifetimes, Clock clock) {
        this.users = users;
        this.refreshTokens = refreshTokens;
        this.passwords = passwords;
        this.jwt = jwt;
        this.lifetimes = lifetimes;
        this.clock = clock;
    }

    public User register(String username, String password) {
        String name = normalise(username);
        if (users.findByUsername(name).isPresent()) {
            throw ApiException.conflict("That username is already taken.");
        }
        return users.insert(name, passwords.hash(password), Role.USER, now());
    }

    /** Creates the administrator if missing. Refuses to hand admin rights to an existing user. */
    public void ensureAdmin(String username, String password) {
        String name = normalise(username);
        Optional<User> existing = users.findByUsername(name);
        if (existing.isEmpty()) {
            users.insert(name, passwords.hash(password), Role.ADMIN, now());
        } else if (existing.get().role() != Role.ADMIN) {
            throw new IllegalStateException("Cannot create administrator: '" + name + "' is an ordinary user");
        }
    }

    @Transactional
    public TokenResponse login(String username, String password) {
        Optional<User> user = users.findByUsername(normalise(username));
        if (user.isEmpty()) {
            passwords.burn(password);
        }
        // One message for both causes, so the reply does not confirm that an account exists.
        User known = user.filter(u -> passwords.matches(password, u.passwordHash()))
                .orElseThrow(() -> ApiException.unauthorized("Wrong username or password."));
        refreshTokens.deleteExpired(known.id(), now());
        return issue(known, UUID.randomUUID().toString());
    }

    /**
     * Swaps a refresh token for a new pair. A token presented twice means it was copied, and there
     * is no telling whether thief or owner came first, so every token from that login is revoked.
     *
     * <p>{@code noRollbackFor} matters: the revocation must survive the exception thrown after it.
     */
    @Transactional(noRollbackFor = ApiException.class)
    public TokenResponse refresh(String refreshToken) {
        RefreshTokenRepository.Row row = refreshTokens.findByHash(sha256(refreshToken))
                .orElseThrow(AuthService::badRefreshToken);
        if (!now().isBefore(row.expiresAt())) {
            throw badRefreshToken();
        }
        if (!refreshTokens.markUsed(row.id(), now())) {
            refreshTokens.deleteFamily(row.familyId());
            throw badRefreshToken();
        }
        // Reloaded so that the new access token carries the user's current role.
        User user = users.findById(row.userId()).orElseThrow(AuthService::badRefreshToken);
        return issue(user, row.familyId());
    }

    /** Ends the session a refresh token belongs to. Unknown tokens are ignored, so it is idempotent. */
    @Transactional
    public void logout(String refreshToken) {
        refreshTokens.findByHash(sha256(refreshToken)).ifPresent(row -> refreshTokens.deleteFamily(row.familyId()));
    }

    public User profile(AuthUser caller) {
        return users.findById(caller.id())
                .orElseThrow(() -> ApiException.unauthorized("This account no longer exists."));
    }

    private TokenResponse issue(User user, String familyId) {
        byte[] bytes = new byte[32];
        random.nextBytes(bytes);
        String refreshToken = Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
        refreshTokens.insert(user.id(), familyId, sha256(refreshToken), now().plus(lifetimes.refresh()));
        return new TokenResponse(jwt.issue(user.toAuthUser(), lifetimes.access()), "Bearer",
                lifetimes.access().toSeconds(), refreshToken);
    }

    /** A fast hash is enough here, unlike for passwords: 256 random bits cannot be guessed. */
    private static String sha256(String text) {
        try {
            return HexFormat.of().formatHex(
                    MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private Instant now() {
        return clock.instant().truncatedTo(ChronoUnit.MICROS); // the database's precision
    }

    private static String normalise(String username) {
        return username.toLowerCase(Locale.ROOT);
    }

    private static ApiException badRefreshToken() {
        return ApiException.unauthorized("The refresh token is invalid, expired or already used.");
    }
}
