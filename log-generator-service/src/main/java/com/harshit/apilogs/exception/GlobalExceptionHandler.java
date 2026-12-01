package com.harshit.apilogs.exception;

import jakarta.servlet.http.HttpServletRequest;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.ErrorResponse;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

import java.time.Instant;
import java.util.Map;

/**
 * Converts exceptions into proper HTTP error responses.
 *
 * Why this matters for the pipeline: the response status is set HERE, before control
 * returns to RequestLoggingFilter. So the filter logs the correct code (400/404/500/503)
 * instead of a misleading 200.
 */
@RestControllerAdvice
public class GlobalExceptionHandler {

    @ExceptionHandler(SimulatedApiException.class)
    public ResponseEntity<Map<String, Object>> handleSimulated(SimulatedApiException ex,
                                                               HttpServletRequest request) {
        return build(ex.getStatus(), ex.getMessage(), request);
    }

    /**
     * Safety net for everything else.
     * Spring's own web errors (unknown route -> 404, wrong HTTP method -> 405, ...) implement
     * ErrorResponse and already carry the right status - keep it instead of turning them into 500.
     * Anything truly unexpected becomes a 500.
     */
    @ExceptionHandler(Exception.class)
    public ResponseEntity<Map<String, Object>> handleUnexpected(Exception ex,
                                                                HttpServletRequest request) {
        if (ex instanceof ErrorResponse errorResponse) {
            HttpStatus status = HttpStatus.valueOf(errorResponse.getStatusCode().value());
            return build(status, status.getReasonPhrase(), request);
        }
        return build(HttpStatus.INTERNAL_SERVER_ERROR, "Unexpected error", request);
    }

    private ResponseEntity<Map<String, Object>> build(HttpStatus status, String message,
                                                      HttpServletRequest request) {
        Map<String, Object> body = Map.of(
                "timestamp", Instant.now().toString(),
                "status", status.value(),
                "error", status.getReasonPhrase(),
                "message", message,
                "path", request.getRequestURI()
        );
        return ResponseEntity.status(status).body(body);
    }
}
