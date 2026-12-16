package dev.csprojects.blog.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/** Settings under {@code blog.*} in application.yml. */
@ConfigurationProperties("blog")
public record BlogProperties(
        @DefaultValue("") String jwtSecret,
        @DefaultValue("blog-api") String issuer,
        @DefaultValue("15m") Duration accessTokenTtl,
        @DefaultValue("14d") Duration refreshTokenTtl,
        @DefaultValue("600000") int passwordIterations,
        @DefaultValue("") String adminUsername,
        @DefaultValue("") String adminPassword) {

    /** Overridden so that logging the settings can never print the secrets. */
    @Override
    public String toString() {
        return "BlogProperties[issuer=%s, accessTokenTtl=%s, refreshTokenTtl=%s]"
                .formatted(issuer, accessTokenTtl, refreshTokenTtl);
    }
}
