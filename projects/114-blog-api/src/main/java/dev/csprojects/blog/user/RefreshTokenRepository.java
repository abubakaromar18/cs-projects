package dev.csprojects.blog.user;

import dev.csprojects.blog.db.Sql;
import java.time.Instant;
import java.util.Optional;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class RefreshTokenRepository {
    public record Row(long id, long userId, String familyId, Instant expiresAt) {
    }

    private final JdbcTemplate jdbc;

    public RefreshTokenRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public void insert(long userId, String familyId, String hash, Instant expiresAt) {
        jdbc.update("insert into refresh_tokens (user_id, family_id, token_hash, expires_at) values (?, ?, ?, ?)",
                userId, familyId, hash, Sql.timestamp(expiresAt));
    }

    public Optional<Row> findByHash(String hash) {
        return jdbc.query("select * from refresh_tokens where token_hash = ?",
                (rs, row) -> new Row(rs.getLong("id"), rs.getLong("user_id"), rs.getString("family_id"),
                        Sql.instant(rs, "expires_at")), hash).stream().findFirst();
    }

    /**
     * Claims a token for its single use. The check and the write are one statement, so of two
     * concurrent requests with the same token exactly one gets {@code true}.
     */
    public boolean markUsed(long id, Instant now) {
        return jdbc.update("update refresh_tokens set used_at = ? where id = ? and used_at is null",
                Sql.timestamp(now), id) == 1;
    }

    public void deleteFamily(String familyId) {
        jdbc.update("delete from refresh_tokens where family_id = ?", familyId);
    }

    public void deleteExpired(long userId, Instant now) {
        jdbc.update("delete from refresh_tokens where user_id = ? and expires_at <= ?", userId, Sql.timestamp(now));
    }
}
