package dev.csprojects.blog.post;

import dev.csprojects.blog.db.Sql;
import dev.csprojects.blog.paging.Cursor;
import dev.csprojects.blog.paging.PageRequest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowCallbackHandler;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

@Repository
public class PostRepository {
    private static final String SELECT = "select p.*, u.username from posts p join users u on u.id = p.author_id";

    private static final RowMapper<Post> MAPPER = (rs, row) -> new Post(rs.getLong("id"), rs.getLong("author_id"),
            rs.getString("username"), rs.getString("slug"), rs.getString("title"), rs.getString("body"),
            PostStatus.valueOf(rs.getString("status")), rs.getLong("version"), Sql.instant(rs, "created_at"),
            Sql.instant(rs, "updated_at"), Sql.instant(rs, "published_at"), List.of());

    private final JdbcTemplate jdbc;

    public PostRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public Optional<Post> findBySlug(String slug) {
        return withTags(jdbc.query(SELECT + " where p.slug = ?", MAPPER, slug)).stream().findFirst();
    }

    public boolean slugExists(String slug) {
        return jdbc.queryForObject("select count(*) from posts where slug = ?", Long.class, slug) > 0;
    }

    /**
     * Published posts, newest first, starting just after {@code after}. This is keyset pagination:
     * the WHERE clause seeks straight to the position, where OFFSET would read and discard every
     * earlier row, and would repeat or skip rows when posts are published between requests.
     */
    public List<Post> feed(PostFilter filter, Cursor after, int limit) {
        // Only fixed fragments are concatenated. Every value from the client is a bound parameter.
        StringBuilder sql = new StringBuilder(SELECT).append(" where p.status = 'PUBLISHED'");
        List<Object> args = new ArrayList<>();
        if (filter.author() != null) {
            sql.append(" and u.username = ?");
            args.add(filter.author().toLowerCase(Locale.ROOT));
        }
        if (filter.tag() != null) {
            sql.append(" and exists (select 1 from post_tags t where t.post_id = p.id and t.tag = ?)");
            args.add(filter.tag().toLowerCase(Locale.ROOT));
        }
        if (filter.query() != null) {
            sql.append(" and (lower(p.title) like ? escape '!' or lower(p.body) like ? escape '!')");
            String pattern = "%" + escapeLike(filter.query().toLowerCase(Locale.ROOT)) + "%";
            args.add(pattern);
            args.add(pattern);
        }
        if (after != null) {
            sql.append(" and (p.published_at, p.id) < (?, ?)");
            args.add(Sql.timestamp(after.publishedAt()));
            args.add(after.id());
        }
        sql.append(" order by p.published_at desc, p.id desc limit ?");
        args.add(limit);
        return withTags(jdbc.query(sql.toString(), MAPPER, args.toArray()));
    }

    public List<Post> findByAuthor(long authorId, PageRequest page) {
        return withTags(jdbc.query(SELECT + " where p.author_id = ? order by p.id desc limit ? offset ?",
                MAPPER, authorId, page.size(), page.offset()));
    }

    public long countByAuthor(long authorId) {
        return jdbc.queryForObject("select count(*) from posts where author_id = ?", Long.class, authorId);
    }

    /** Inserts a post, ignoring its id, and returns the new id. */
    public long insert(Post post) {
        long id = Sql.insert(jdbc, """
                insert into posts (author_id, slug, title, body, status, version, created_at, updated_at, published_at)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                post.authorId(), post.slug(), post.title(), post.body(), post.status().name(), post.version(),
                Sql.timestamp(post.createdAt()), Sql.timestamp(post.updatedAt()), Sql.timestamp(post.publishedAt()));
        insertTags(id, post.tags());
        return id;
    }

    /**
     * Saves a post only if it is still at {@code expectedVersion}. Returns false if someone else
     * changed or deleted it first. Being a single statement, it needs no lock.
     */
    public boolean update(Post post, long expectedVersion) {
        int changed = jdbc.update("""
                update posts set title = ?, body = ?, status = ?, version = ?, updated_at = ?, published_at = ?
                where id = ? and version = ?""",
                post.title(), post.body(), post.status().name(), post.version(), Sql.timestamp(post.updatedAt()),
                Sql.timestamp(post.publishedAt()), post.id(), expectedVersion);
        if (changed == 0) {
            return false;
        }
        jdbc.update("delete from post_tags where post_id = ?", post.id());
        insertTags(post.id(), post.tags());
        return true;
    }

    public void delete(long id) {
        jdbc.update("delete from posts where id = ?", id);
    }

    private void insertTags(long postId, List<String> tags) {
        for (String tag : tags) {
            jdbc.update("insert into post_tags (post_id, tag) values (?, ?)", postId, tag);
        }
    }

    /** Loads the tags of a whole page with one query, rather than one query per post (the N+1 problem). */
    private List<Post> withTags(List<Post> posts) {
        if (posts.isEmpty()) {
            return posts;
        }
        Map<Long, List<String>> tags = new HashMap<>();
        String placeholders = String.join(", ", Collections.nCopies(posts.size(), "?"));
        RowCallbackHandler collect = rs ->
                tags.computeIfAbsent(rs.getLong("post_id"), id -> new ArrayList<>()).add(rs.getString("tag"));
        jdbc.query("select post_id, tag from post_tags where post_id in (" + placeholders + ") order by tag",
                collect, posts.stream().map(Post::id).toArray());
        return posts.stream().map(p -> p.withTags(tags.getOrDefault(p.id(), List.of()))).toList();
    }

    /** Makes % and _ match literally. */
    private static String escapeLike(String text) {
        return text.replace("!", "!!").replace("%", "!%").replace("_", "!_");
    }
}
