/*
 * pattern.c - a self-contained glob matcher.
 *
 * We could call fnmatch(3), but writing it shows the classic linear-time
 * wildcard algorithm: walk pattern and name together, and when a '*' is
 * seen remember where it was. On a later mismatch, backtrack to just after
 * that star and let it swallow one more character. Only the most recent
 * star ever needs revisiting, because any earlier star could only absorb
 * text that the later one can absorb too. This gives O(|pat| * |name|)
 * worst case with O(1) extra memory and no recursion.
 */
#include "pattern.h"

#include <stddef.h>
#include <string.h>

/*
 * Try to match a bracket expression starting at pat (which points just past
 * the '['). On success returns a pointer just past the closing ']' and sets
 * *matched. If the class is unterminated returns NULL so the caller can
 * treat '[' as a literal character.
 */
static const char *match_class(const char *pat, char c, int *matched) {
    int negate = 0, hit = 0;
    if (*pat == '!' || *pat == '^') {
        negate = 1;
        pat++;
    }
    /* A ']' right after '[' (or '[!') is a literal member, not the end. */
    int first = 1;
    while (*pat && (first || *pat != ']')) {
        first = 0;
        char lo = *pat;
        if (lo == '\\' && pat[1])
            lo = *++pat;
        pat++;
        if (*pat == '-' && pat[1] && pat[1] != ']') {
            char hi = pat[1];
            if (hi == '\\' && pat[2]) {
                hi = pat[2];
                pat++;
            }
            pat += 2;
            if ((unsigned char)lo <= (unsigned char)c && (unsigned char)c <= (unsigned char)hi)
                hit = 1;
        } else if (lo == c) {
            hit = 1;
        }
    }
    if (*pat != ']')
        return NULL;
    *matched = hit ^ negate;
    return pat + 1;
}

int glob_match(const char *pat, const char *name) {
    const char *star_pat = NULL;   /* pattern position just after last '*' */
    const char *star_name = NULL;  /* name position that star currently ends at */

    while (*name) {
        if (*pat == '*') {
            while (*pat == '*')
                pat++;              /* collapse "**" */
            if (!*pat)
                return 1;           /* trailing star eats the rest */
            star_pat = pat;
            star_name = name;
            continue;
        }

        int ok = 0;
        const char *next = pat + 1;
        if (*pat == '?') {
            ok = 1;
        } else if (*pat == '[') {
            int m = 0;
            const char *after = match_class(pat + 1, *name, &m);
            if (after) {
                ok = m;
                next = after;
            } else {
                ok = (*name == '[');   /* unterminated: literal '[' */
            }
        } else if (*pat == '\\' && pat[1]) {
            ok = (pat[1] == *name);
            next = pat + 2;
        } else if (*pat) {
            ok = (*pat == *name);
        }

        if (ok) {
            pat = next;
            name++;
        } else if (star_pat) {
            /* Backtrack: let the last star absorb one more character. */
            pat = star_pat;
            name = ++star_name;
        } else {
            return 0;
        }
    }
    while (*pat == '*')
        pat++;
    return *pat == '\0';
}

int pattern_list_match(const char *list, const char *name) {
    if (!list)
        return 0;
    /* Copy each alternative into a small buffer; patterns are short. */
    char buf[1024];
    const char *p = list;
    for (;;) {
        const char *bar = strchr(p, '|');
        size_t n = bar ? (size_t)(bar - p) : strlen(p);
        if (n >= sizeof buf)
            n = sizeof buf - 1;
        memcpy(buf, p, n);
        buf[n] = '\0';
        if (n > 0 && glob_match(buf, name))
            return 1;
        if (!bar)
            return 0;
        p = bar + 1;
    }
}
