package dev.csprojects.blog.user;

import dev.csprojects.blog.security.AuthUser;
import dev.csprojects.blog.security.Role;
import java.time.Instant;

/** A row of {@code users}. Never serialised: responses use {@link AuthDtos.UserView}. */
public record User(long id, String username, String passwordHash, Role role, Instant createdAt) {
    AuthUser toAuthUser() {
        return new AuthUser(id, username, role);
    }
}
