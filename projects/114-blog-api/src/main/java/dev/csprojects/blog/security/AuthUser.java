package dev.csprojects.blog.security;

/**
 * The caller, as proven by a verified access token. Services take one for every write, so an
 * endpoint that forgets to authenticate does not compile.
 */
public record AuthUser(long id, String username, Role role) {
    public boolean isAdmin() {
        return role == Role.ADMIN;
    }
}
