package dev.csprojects.blog;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.module.SimpleModule;
import com.fasterxml.jackson.databind.ser.std.ToStringSerializer;
import dev.csprojects.blog.comment.CommentController;
import dev.csprojects.blog.comment.CommentRepository;
import dev.csprojects.blog.comment.CommentService;
import dev.csprojects.blog.error.ApiExceptionHandler;
import dev.csprojects.blog.post.PostController;
import dev.csprojects.blog.post.PostRepository;
import dev.csprojects.blog.post.PostService;
import dev.csprojects.blog.security.AuthUserResolver;
import dev.csprojects.blog.security.JwtCodec;
import dev.csprojects.blog.security.PasswordHasher;
import dev.csprojects.blog.user.AuthController;
import dev.csprojects.blog.user.AuthService;
import dev.csprojects.blog.user.RefreshTokenRepository;
import dev.csprojects.blog.user.TokenLifetimes;
import dev.csprojects.blog.user.UserRepository;
import java.lang.reflect.AccessibleObject;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import net.sf.cglib.proxy.Enhancer;
import net.sf.cglib.proxy.MethodInterceptor;
import org.aopalliance.intercept.MethodInvocation;
import org.h2.jdbcx.JdbcConnectionPool;
import org.springframework.core.io.FileSystemResource;
import org.springframework.http.converter.json.MappingJackson2HttpMessageConverter;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.AnnotationTransactionAttributeSource;
import org.springframework.transaction.interceptor.TransactionInterceptor;
import org.springframework.validation.beanvalidation.LocalValidatorFactoryBean;

/**
 * Stand-in for the Spring Boot version of this class, used by {@code make offline-test}. It wires
 * the real controllers, services, repositories and schema into plain Spring MVC by hand, using the
 * old Spring 4.3 that Debian and Ubuntu package. Transactions are real.
 */
abstract class TestApp {
    private static final Wiring APP = new Wiring();

    protected final MockMvc mvc = APP.mvc;
    protected final JdbcTemplate jdbc = APP.jdbc;
    protected final ObjectMapper json = APP.json;
    protected final AuthService auth = APP.auth;
    protected final MutableClock clock = APP.clock;

    private static final class Wiring {
        final MutableClock clock = new MutableClock();
        final ObjectMapper json = new ObjectMapper().registerModule(
                new SimpleModule().addSerializer(Instant.class, ToStringSerializer.instance));
        final JdbcTemplate jdbc;
        final AuthService auth;
        final MockMvc mvc;

        Wiring() {
            JdbcConnectionPool database = JdbcConnectionPool.create("jdbc:h2:mem:blog-test;DB_CLOSE_DELAY=-1", "sa", "");
            new ResourceDatabasePopulator(new FileSystemResource(
                    Path.of("src/main/resources/schema.sql").toFile())).execute(database);
            jdbc = new JdbcTemplate(database);
            TransactionInterceptor transactions = new TransactionInterceptor(
                    new DataSourceTransactionManager(database), new AnnotationTransactionAttributeSource());

            JwtCodec jwt = new JwtCodec("test-only-secret-that-is-32-bytes-long".getBytes(StandardCharsets.UTF_8),
                    "blog-api", json, clock);
            auth = transactional(transactions, new AuthService(new UserRepository(jdbc),
                    new RefreshTokenRepository(jdbc), new PasswordHasher(1000), jwt,
                    new TokenLifetimes(Duration.ofMinutes(15), Duration.ofDays(14)), clock));
            PostService posts = transactional(transactions, new PostService(new PostRepository(jdbc), clock));
            CommentService comments = transactional(transactions,
                    new CommentService(new CommentRepository(jdbc), posts, clock));

            LocalValidatorFactoryBean validator = new LocalValidatorFactoryBean();
            validator.afterPropertiesSet();
            mvc = MockMvcBuilders.standaloneSetup(new AuthController(auth), new PostController(posts),
                            new CommentController(comments))
                    .setControllerAdvice(new ApiExceptionHandler())
                    .setCustomArgumentResolvers(new AuthUserResolver(jwt))
                    .setMessageConverters(new MappingJackson2HttpMessageConverter(json))
                    .setValidator(validator)
                    .build();
        }

        /**
         * Does what Spring Boot does on finding @Transactional: puts a generated subclass in front of
         * the bean that runs Spring's interceptor around each call. Uses the stand-alone cglib
         * because the copy inside Debian's Spring does not work.
         */
        @SuppressWarnings("unchecked")
        private static <T> T transactional(TransactionInterceptor advice, T target) {
            Enhancer enhancer = new Enhancer();
            enhancer.setSuperclass(target.getClass());
            enhancer.setCallback((MethodInterceptor) (proxy, method, args, superMethod) ->
                    advice.invoke(new Call(target, method, args)));
            // Every call goes to the target, so the proxy's own fields can stay null.
            Class<?>[] types = target.getClass().getConstructors()[0].getParameterTypes();
            return (T) enhancer.create(types, new Object[types.length]);
        }
    }

    private record Call(Object target, Method method, Object[] args) implements MethodInvocation {
        @Override
        public Object proceed() throws Throwable {
            try {
                return method.invoke(target, args);
            } catch (InvocationTargetException e) {
                throw e.getCause();
            }
        }

        @Override
        public Object getThis() {
            return target;
        }

        @Override
        public AccessibleObject getStaticPart() {
            return method;
        }

        @Override
        public Method getMethod() {
            return method;
        }

        @Override
        public Object[] getArguments() {
            return args;
        }
    }
}
