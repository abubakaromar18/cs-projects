# Blog API

A REST API for a blog, written in Java 21 with Spring Boot: posts with drafts and tags, comments,
JWT authentication with refresh-token rotation, and two kinds of pagination.

JWT signing, password hashing and keyset pagination are implemented directly on the JDK and plain SQL
instead of being hidden behind libraries, so each can be read and tested on its own.

> **What was tested.** This was built in a sandbox that could not reach Maven Central, so **`mvn test` and
> the Spring Boot start-up have not been run**. All 55 tests pass through `make offline-test`, which runs
> the same controllers, services, repositories and `schema.sql` on Ubuntu's packaged Spring 4.3, with real
> HTTP handling (MockMvc), real transactions and an H2 database. Not covered: `pom.xml`,
> `application.yml`, `BlogApplication` and `config/`, which were only compiled against stubs.

## Run it

Needs JDK 21 and Maven.

```sh
export BLOG_JWT_SECRET=$(openssl rand -base64 48)
mvn spring-boot:run        # http://localhost:8080, data in ./data
mvn test
```

| Variable | Purpose |
| --- | --- |
| `BLOG_JWT_SECRET` | Signing key, at least 32 bytes. If unset, a random key is made at each start |
| `BLOG_ADMIN_USERNAME`, `BLOG_ADMIN_PASSWORD` | Set both to create an administrator at start-up |
| `BLOG_DB_URL`, `BLOG_DB_USER`, `BLOG_DB_PASSWORD` | Another H2 database |

Without access to Maven Central, `make offline-test` uses Debian/Ubuntu packages (listed in the `Makefile`).

Serve it over HTTPS in production. Passwords and bearer tokens are readable on plain HTTP.

## Endpoints

| Method and path | Who | Does |
| --- | --- | --- |
| `POST /api/auth/register` | anyone | Create an account |
| `POST /api/auth/login` | anyone | Get an access token (15 min) and a refresh token (14 days) |
| `POST /api/auth/refresh` | refresh token | Swap it for a new pair |
| `POST /api/auth/logout` | refresh token | End that session |
| `GET /api/me` | user | Own profile |
| `GET /api/me/posts?page=&size=` | user | Own posts, drafts included |
| `GET /api/posts?cursor=&limit=&author=&tag=&q=` | anyone | Published posts, newest first |
| `GET /api/posts/{slug}` | anyone | One post. Drafts: only the author and admins |
| `POST /api/posts` | user | Create a post (`DRAFT` unless `status` says otherwise) |
| `PUT /api/posts/{slug}` | author, admin | Replace it. Honours `If-Match` |
| `DELETE /api/posts/{slug}` | author, admin | Delete it and its comments |
| `GET /api/posts/{slug}/comments?page=&size=` | anyone | Comments, oldest first |
| `POST /api/posts/{slug}/comments` | user | Comment on a published post |
| `PUT /api/comments/{id}` | comment author | Edit |
| `DELETE /api/comments/{id}` | comment author, post author, admin | Delete |

## Example

```sh
api=http://localhost:8080/api
json='Content-Type: application/json'

curl -s $api/auth/register -H "$json" -d '{"username":"ada","password":"correct horse battery"}'
token=$(curl -s $api/auth/login -H "$json" \
  -d '{"username":"ada","password":"correct horse battery"}' | jq -r .accessToken)

curl -si $api/posts -H "$json" -H "Authorization: Bearer $token" \
  -d '{"title":"Hello world","body":"My first post.","tags":["intro"],"status":"PUBLISHED"}'
```

The last call answers `201` with `Location: /api/posts/hello-world`, `ETag: "1-1"` and:

```json
{"slug":"hello-world","title":"Hello world","body":"My first post.","author":"ada","status":"PUBLISHED",
 "tags":["intro"],"version":1,"createdAt":"2026-01-01T12:00:00Z","updatedAt":"2026-01-01T12:00:00Z",
 "publishedAt":"2026-01-01T12:00:00Z"}
```

`GET /api/posts` returns `{"items": [...], "nextCursor": "..."}`. Pass `nextCursor` back as `cursor` until it
is `null`. Errors are `application/problem+json` (RFC 9457):

```json
{"type":"about:blank","title":"Unauthorized","status":401,"detail":"The access token is invalid or has expired."}
```

## Key CS concepts

| Concept | Where |
| --- | --- |
| **Message authentication:** HS256 tokens checked in constant time, with the algorithm fixed by the server, which defeats `alg: none` | `security/JwtCodec` |
| **Password hashing:** salted PBKDF2 whose cost is stored with the hash; unknown users cost the same time as known ones | `security/PasswordHasher` |
| **Stateless and stateful sessions:** access tokens need no lookup but cannot be revoked, so they are short-lived; refresh tokens work once, and reuse revokes the session | `user/AuthService` |
| **Keyset pagination:** seeks on `(published_at, id)`, so deep pages stay fast and new posts never cause repeats | `post/PostRepository`, `paging/Cursor` |
| **Offset pagination**, for lists where page numbers and totals matter more | `paging/OffsetPage` |
| **Optimistic concurrency:** `ETag`/`If-Match` across requests, and compare-and-set on `version` within one | `post/PostService` |
| **Atomic claim:** one `UPDATE ... WHERE used_at IS NULL` decides a race without a lock | `user/RefreshTokenRepository` |
| **Transaction boundaries:** revoking a stolen session must commit even though the request fails | `AuthService.refresh` |
| **Avoiding N+1 queries:** tags for a whole page load in one query | `PostRepository.withTags` |
| **Types as policy:** writes take an `AuthUser`, which controllers get only from a verified token | `security/AuthUserResolver` |

## Tests

55 tests. The token and password code is checked against published RFC vectors. The API tests use a clock
they can move, so expiry is tested without waiting. The concurrency tests fire eight identical requests at once.

```
src/main/java/dev/csprojects/blog/
  security/  user/     tokens, passwords, accounts
  post/  comment/      controller -> service -> repository
  paging/  error/  db/ shared pieces
  config/              Spring Boot wiring
offline/               replaces one test class for `make offline-test`
```

## Limitations

- There is no rate limiting. Put a limiter in front of `/api/auth/*` before exposing this to the internet.
- A changed role takes effect when the access token is next refreshed.
- `q` is a substring search that scans the table.

## Possible extensions

- Login throttling per account and address
- PostgreSQL with Flyway migrations and full-text search
- RS256 or Ed25519 signatures with key rotation through a JWKS endpoint
- Threaded replies, likes, image uploads, an RSS feed
- An OpenAPI description with springdoc
