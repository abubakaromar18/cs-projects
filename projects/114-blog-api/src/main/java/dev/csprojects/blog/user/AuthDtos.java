package dev.csprojects.blog.user;

import dev.csprojects.blog.security.Role;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.time.Instant;

/** Request and response bodies of the authentication endpoints. */
public final class AuthDtos {
    private AuthDtos() {
    }

    public record RegisterRequest(
            @NotNull(message = "is required")
            @Pattern(regexp = "[A-Za-z0-9_]{3,30}", message = "must be 3 to 30 letters, digits or underscores")
            String username,
            // The upper bound stops huge passwords from being used to burn CPU.
            @NotNull(message = "is required")
            @Size(min = 10, max = 128, message = "must be 10 to 128 characters")
            String password) {
    }

    public record LoginRequest(
            @NotBlank(message = "is required") @Size(max = 30, message = "is too long") String username,
            @NotBlank(message = "is required") @Size(max = 128, message = "is too long") String password) {
    }

    public record RefreshRequest(
            @NotBlank(message = "is required") @Size(max = 100, message = "is too long") String refreshToken) {
    }

    public record TokenResponse(String accessToken, String tokenType, long expiresIn, String refreshToken) {
    }

    public record UserView(long id, String username, Role role, Instant createdAt) {
        static UserView of(User user) {
            return new UserView(user.id(), user.username(), user.role(), user.createdAt());
        }
    }
}
