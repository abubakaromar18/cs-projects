package dev.csprojects.blog.user;

import dev.csprojects.blog.security.AuthUser;
import dev.csprojects.blog.user.AuthDtos.LoginRequest;
import dev.csprojects.blog.user.AuthDtos.RefreshRequest;
import dev.csprojects.blog.user.AuthDtos.RegisterRequest;
import dev.csprojects.blog.user.AuthDtos.TokenResponse;
import dev.csprojects.blog.user.AuthDtos.UserView;
import jakarta.validation.Valid;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api")
public class AuthController {
    private final AuthService auth;

    public AuthController(AuthService auth) {
        this.auth = auth;
    }

    @PostMapping("/auth/register")
    @ResponseStatus(HttpStatus.CREATED)
    public UserView register(@Valid @RequestBody RegisterRequest request) {
        return UserView.of(auth.register(request.username(), request.password()));
    }

    @PostMapping("/auth/login")
    public ResponseEntity<TokenResponse> login(@Valid @RequestBody LoginRequest request) {
        return uncached(auth.login(request.username(), request.password()));
    }

    @PostMapping("/auth/refresh")
    public ResponseEntity<TokenResponse> refresh(@Valid @RequestBody RefreshRequest request) {
        return uncached(auth.refresh(request.refreshToken()));
    }

    @PostMapping("/auth/logout")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void logout(@Valid @RequestBody RefreshRequest request) {
        auth.logout(request.refreshToken());
    }

    @GetMapping("/me")
    public UserView me(AuthUser caller) {
        return UserView.of(auth.profile(caller));
    }

    private static ResponseEntity<TokenResponse> uncached(TokenResponse tokens) {
        return ResponseEntity.ok().header(HttpHeaders.CACHE_CONTROL, "no-store").body(tokens);
    }
}
