package dev.csprojects.blog.comment;

import dev.csprojects.blog.db.Sql;
import dev.csprojects.blog.paging.PageRequest;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

@Repository
public class CommentRepository {
    private static final String SELECT = """
            select c.*, u.username, p.author_id as post_author_id
            from comments c join users u on u.id = c.author_id join posts p on p.id = c.post_id""";

    private static final RowMapper<Comment> MAPPER = (rs, row) -> new Comment(rs.getLong("id"),
            rs.getLong("post_author_id"), rs.getLong("author_id"), rs.getString("username"), rs.getString("body"),
            Sql.instant(rs, "created_at"), Sql.instant(rs, "updated_at"));

    private final JdbcTemplate jdbc;

    public CommentRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public Optional<Comment> findById(long id) {
        return jdbc.query(SELECT + " where c.id = ?", MAPPER, id).stream().findFirst();
    }

    /** Oldest first, as a conversation reads. */
    public List<Comment> findByPost(long postId, PageRequest page) {
        return jdbc.query(SELECT + " where c.post_id = ? order by c.id limit ? offset ?",
                MAPPER, postId, page.size(), page.offset());
    }

    public long countByPost(long postId) {
        return jdbc.queryForObject("select count(*) from comments where post_id = ?", Long.class, postId);
    }

    public long insert(long postId, long authorId, String body, Instant now) {
        return Sql.insert(jdbc,
                "insert into comments (post_id, author_id, body, created_at, updated_at) values (?, ?, ?, ?, ?)",
                postId, authorId, body, Sql.timestamp(now), Sql.timestamp(now));
    }

    public void updateBody(long id, String body, Instant now) {
        jdbc.update("update comments set body = ?, updated_at = ? where id = ?", body, Sql.timestamp(now), id);
    }

    public void delete(long id) {
        jdbc.update("delete from comments where id = ?", id);
    }
}
