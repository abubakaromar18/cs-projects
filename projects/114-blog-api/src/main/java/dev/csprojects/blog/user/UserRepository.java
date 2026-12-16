package dev.csprojects.blog.user;

import dev.csprojects.blog.db.Sql;
import dev.csprojects.blog.security.Role;
import java.time.Instant;
import java.util.Optional;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

@Repository
public class UserRepository {
    private static final RowMapper<User> MAPPER = (rs, row) -> new User(rs.getLong("id"), rs.getString("username"),
            rs.getString("password_hash"), Role.valueOf(rs.getString("role")), Sql.instant(rs, "created_at"));

    private final JdbcTemplate jdbc;

    public UserRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public Optional<User> findByUsername(String username) {
        return jdbc.query("select * from users where username = ?", MAPPER, username).stream().findFirst();
    }

    public Optional<User> findById(long id) {
        return jdbc.query("select * from users where id = ?", MAPPER, id).stream().findFirst();
    }

    public User insert(String username, String passwordHash, Role role, Instant now) {
        long id = Sql.insert(jdbc, "insert into users (username, password_hash, role, created_at) values (?, ?, ?, ?)",
                username, passwordHash, role.name(), Sql.timestamp(now));
        return new User(id, username, passwordHash, role, now);
    }
}
