package dev.csprojects.blog.post;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class PostTextTest {
    @Test
    void slugs() {
        assertEquals("hello-world", Slugs.of("  Hello,   World! "));
        assertEquals("creme-brulee", Slugs.of("Crème Brûlée"));
        assertEquals("post", Slugs.of("日本語"));
        assertEquals("post", Slugs.of("!!!"));
        assertEquals("a".repeat(80), Slugs.of("a".repeat(200)));
        assertEquals("a".repeat(79), Slugs.of("a".repeat(79) + " b"));
    }

    @Test
    void excerpts() {
        assertEquals("one two", PostDtos.excerptOf(" one\n\n two "));
        assertEquals("x".repeat(200), PostDtos.excerptOf("x".repeat(200)));
        assertEquals("x".repeat(200) + "…", PostDtos.excerptOf("x".repeat(201)));
        assertEquals("😀".repeat(200) + "…", PostDtos.excerptOf("😀".repeat(201)));
    }
}
