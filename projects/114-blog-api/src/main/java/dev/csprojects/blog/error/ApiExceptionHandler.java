package dev.csprojects.blog.error;

import java.util.Map;
import java.util.TreeMap;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.validation.FieldError;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

/**
 * Turns exceptions into problem+json. Runs before Spring Boot's own problem-details advice, which
 * would otherwise claim validation errors first and drop the per-field messages. There is
 * deliberately no catch-all: it would turn the framework's 404s and 405s into 500s.
 */
@RestControllerAdvice
@Order(Ordered.HIGHEST_PRECEDENCE)
public class ApiExceptionHandler {

    @ExceptionHandler
    public ResponseEntity<Problem> handle(ApiException e) {
        return problem(e.status(), e.getMessage(), null);
    }

    @ExceptionHandler
    public ResponseEntity<Problem> handle(MethodArgumentNotValidException e) {
        Map<String, String> errors = new TreeMap<>();
        for (FieldError error : e.getBindingResult().getFieldErrors()) {
            errors.merge(error.getField(), String.valueOf(error.getDefaultMessage()), (a, b) -> a + "; " + b);
        }
        return problem(HttpStatus.BAD_REQUEST, "The request body has invalid fields.", errors);
    }

    /** The parser's own message is withheld because it names internal classes. */
    @ExceptionHandler
    public ResponseEntity<Problem> handle(HttpMessageNotReadableException e) {
        return problem(HttpStatus.BAD_REQUEST, "The request body is missing or is not valid JSON for this endpoint.", null);
    }

    @ExceptionHandler
    public ResponseEntity<Problem> handle(MethodArgumentTypeMismatchException e) {
        return problem(HttpStatus.BAD_REQUEST, "Parameter '" + e.getName() + "' has an invalid value.", null);
    }

    /** Two requests raced for the same unique value and this one lost. */
    @ExceptionHandler
    public ResponseEntity<Problem> handle(DuplicateKeyException e) {
        return problem(HttpStatus.CONFLICT, "That value is already taken.", null);
    }

    private static ResponseEntity<Problem> problem(HttpStatus status, String detail, Map<String, String> errors) {
        ResponseEntity.BodyBuilder response = ResponseEntity.status(status)
                .contentType(MediaType.parseMediaType("application/problem+json"));
        if (status == HttpStatus.UNAUTHORIZED) {
            response.header(HttpHeaders.WWW_AUTHENTICATE, "Bearer");
        }
        return response.body(new Problem("about:blank", status.getReasonPhrase(), status.value(), detail, errors));
    }
}
