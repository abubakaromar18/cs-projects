package dev.csprojects.blog.post;

import java.text.Normalizer;
import java.util.Locale;

/** Turns titles into URL path segments. */
public final class Slugs {
    private static final int MAX_LENGTH = 80;

    private Slugs() {
    }

    public static String of(String title) {
        // NFD splits "é" into "e" plus a combining accent, which the next step removes.
        String slug = Normalizer.normalize(title, Normalizer.Form.NFD)
                .replaceAll("\\p{M}+", "")
                .toLowerCase(Locale.ROOT)
                .replaceAll("[^a-z0-9]+", "-");
        if (slug.length() > MAX_LENGTH) {
            slug = slug.substring(0, MAX_LENGTH);
        }
        slug = slug.replaceAll("^-|-$", "");
        return slug.isEmpty() ? "post" : slug;
    }
}
