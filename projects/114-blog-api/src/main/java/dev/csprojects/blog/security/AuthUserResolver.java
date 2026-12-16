package dev.csprojects.blog.security;

import dev.csprojects.blog.error.ApiException;
import java.util.Optional;
import org.springframework.core.MethodParameter;
import org.springframework.http.HttpHeaders;
import org.springframework.web.bind.support.WebDataBinderFactory;
import org.springframework.web.context.request.NativeWebRequest;
import org.springframework.web.method.support.HandlerMethodArgumentResolver;
import org.springframework.web.method.support.ModelAndViewContainer;

/**
 * Supplies controller parameters from the bearer token. {@code AuthUser} makes authentication
 * mandatory (401 without it); {@code Optional<AuthUser>} allows anonymous callers.
 *
 * <p>A token that is present but invalid is always a 401, even on public endpoints: otherwise a
 * client whose token had expired would be silently shown the anonymous view.
 *
 * <p>Spring resolves parameters left to right, so controllers declare this one first. Anonymous
 * callers then get a 401 rather than feedback on their request body.
 */
public final class AuthUserResolver implements HandlerMethodArgumentResolver {
    private static final String PREFIX = "Bearer ";

    private final JwtCodec jwt;

    public AuthUserResolver(JwtCodec jwt) {
        this.jwt = jwt;
    }

    @Override
    public boolean supportsParameter(MethodParameter parameter) {
        return parameter.nestedIfOptional().getNestedParameterType() == AuthUser.class;
    }

    @Override
    public Object resolveArgument(MethodParameter parameter, ModelAndViewContainer container,
                                  NativeWebRequest request, WebDataBinderFactory binderFactory) {
        Optional<AuthUser> user = authenticate(request.getHeader(HttpHeaders.AUTHORIZATION));
        if (parameter.getParameterType() == Optional.class) {
            return user;
        }
        return user.orElseThrow(() -> ApiException.unauthorized("This endpoint needs an access token."));
    }

    private Optional<AuthUser> authenticate(String header) {
        if (header == null) {
            return Optional.empty();
        }
        if (!header.regionMatches(true, 0, PREFIX, 0, PREFIX.length())) {
            throw ApiException.unauthorized("Use the Bearer authentication scheme.");
        }
        try {
            return Optional.of(jwt.verify(header.substring(PREFIX.length()).trim()));
        } catch (JwtCodec.InvalidTokenException e) {
            throw ApiException.unauthorized("The access token is invalid or has expired.");
        }
    }
}
