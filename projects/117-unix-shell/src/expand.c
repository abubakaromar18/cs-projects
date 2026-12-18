#include "expand.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "util.h"

static void append_var(StrBuf *sb, const char *name, size_t len) {
    char *key = xstrndup(name, len);
    const char *val = getenv(key);
    if (val) sb_puts(sb, val);
    free(key);
}

/* raw[*pi] == '$'. Appends the expansion and advances past it. */
static int expand_dollar(const char *raw, size_t *pi, int last_status, StrBuf *sb, char *err,
                         size_t errlen) {
    size_t i = *pi;
    char n = raw[i + 1];
    char num[32];

    if (n == '?') {
        snprintf(num, sizeof num, "%d", last_status);
        sb_puts(sb, num);
        i += 2;
    } else if (n == '$') {
        snprintf(num, sizeof num, "%ld", (long)getpid());
        sb_puts(sb, num);
        i += 2;
    } else if (n == '{') {
        const char *name = raw + i + 2;
        const char *end = strchr(name, '}');
        if (!end) {
            snprintf(err, errlen, "bad substitution: missing '}'");
            return -1;
        }
        size_t len = (size_t)(end - name);
        if (len == 1 && name[0] == '?') {
            snprintf(num, sizeof num, "%d", last_status);
            sb_puts(sb, num);
        } else if (!is_valid_name(name, len)) {
            snprintf(err, errlen, "bad substitution: ${%.*s}", (int)len, name);
            return -1;
        } else {
            append_var(sb, name, len);
        }
        i = (size_t)(end - raw) + 1;
    } else if (isalpha((unsigned char)n) || n == '_') {
        size_t j = i + 1;
        while (isalnum((unsigned char)raw[j]) || raw[j] == '_') j++;
        append_var(sb, raw + i + 1, j - i - 1);
        i = j;
    } else {
        sb_putc(sb, '$'); /* a lone $ is literal */
        i++;
    }
    *pi = i;
    return 0;
}

int expand_word(const char *raw, int last_status, char **out, char *err, size_t errlen) {
    StrBuf sb;
    sb_init(&sb);
    int quoted = 0;
    size_t i = 0;

    /* Tilde expansion applies only to an unquoted leading ~ . */
    if (raw[0] == '~' && (raw[1] == '\0' || raw[1] == '/')) {
        const char *home = getenv("HOME");
        sb_puts(&sb, home ? home : "~");
        i = 1;
    }

    while (raw[i]) {
        char c = raw[i];
        if (c == '\\') {
            quoted = 1;
            if (raw[i + 1]) sb_putc(&sb, raw[i + 1]);
            i += raw[i + 1] ? 2 : 1;
        } else if (c == '\'') {
            quoted = 1;
            i++;
            while (raw[i] && raw[i] != '\'') sb_putc(&sb, raw[i++]);
            if (raw[i]) i++;
        } else if (c == '"') {
            quoted = 1;
            i++;
            while (raw[i] && raw[i] != '"') {
                if (raw[i] == '\\' && raw[i + 1] && strchr("$\"\\`", raw[i + 1])) {
                    sb_putc(&sb, raw[i + 1]);
                    i += 2;
                } else if (raw[i] == '$') {
                    if (expand_dollar(raw, &i, last_status, &sb, err, errlen) < 0) goto fail;
                } else {
                    sb_putc(&sb, raw[i++]);
                }
            }
            if (raw[i]) i++;
        } else if (c == '$') {
            if (expand_dollar(raw, &i, last_status, &sb, err, errlen) < 0) goto fail;
        } else {
            sb_putc(&sb, c);
            i++;
        }
    }

    if (sb.len == 0 && !quoted) {
        sb_free(&sb);
        *out = NULL;
        return 0;
    }
    *out = sb_finish(&sb);
    return 1;

fail:
    sb_free(&sb);
    *out = NULL;
    return -1;
}
