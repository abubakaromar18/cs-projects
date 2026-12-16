package dev.csprojects.blog.user;

import java.time.Duration;

public record TokenLifetimes(Duration access, Duration refresh) {
}
