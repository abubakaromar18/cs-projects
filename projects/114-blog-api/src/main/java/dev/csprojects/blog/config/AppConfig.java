package dev.csprojects.blog.config;

import com.fasterxml.jackson.databind.ObjectMapper;
import dev.csprojects.blog.security.AuthUserResolver;
import dev.csprojects.blog.security.JwtCodec;
import dev.csprojects.blog.security.PasswordHasher;
import dev.csprojects.blog.user.AuthService;
import dev.csprojects.blog.user.TokenLifetimes;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.time.Clock;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.method.support.HandlerMethodArgumentResolver;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

/** Wires the classes that need configuration values. Everything else is component-scanned. */
@Configuration
public class AppConfig {
    private static final Logger log = LoggerFactory.getLogger(AppConfig.class);

    /** Injected wherever the time is needed, so tests can move it. */
    @Bean
    Clock clock() {
        return Clock.systemUTC();
    }

    @Bean
    PasswordHasher passwordHasher(BlogProperties properties) {
        return new PasswordHasher(properties.passwordIterations());
    }

    @Bean
    TokenLifetimes tokenLifetimes(BlogProperties properties) {
        return new TokenLifetimes(properties.accessTokenTtl(), properties.refreshTokenTtl());
    }

    @Bean
    JwtCodec jwtCodec(BlogProperties properties, ObjectMapper json, Clock clock) {
        byte[] key = properties.jwtSecret().getBytes(StandardCharsets.UTF_8);
        if (key.length == 0) {
            // A hard-coded fallback would let anyone who has read the source forge tokens.
            log.warn("blog.jwt-secret is not set. Using a random key: access tokens stop working on restart.");
            key = new byte[32];
            new SecureRandom().nextBytes(key);
        }
        return new JwtCodec(key, properties.issuer(), json, clock);
    }

    @Bean
    WebMvcConfigurer authUserSupport(JwtCodec jwt) {
        return new WebMvcConfigurer() {
            @Override
            public void addArgumentResolvers(List<HandlerMethodArgumentResolver> resolvers) {
                resolvers.add(new AuthUserResolver(jwt));
            }
        };
    }

    @Bean
    ApplicationRunner adminBootstrap(BlogProperties properties, AuthService auth) {
        return args -> {
            if (!properties.adminUsername().isBlank() && !properties.adminPassword().isBlank()) {
                auth.ensureAdmin(properties.adminUsername(), properties.adminPassword());
            }
        };
    }
}
