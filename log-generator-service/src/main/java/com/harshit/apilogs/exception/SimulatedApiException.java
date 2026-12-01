package com.harshit.apilogs.exception;

import org.springframework.http.HttpStatus;

/**
 * Thrown by BehaviorSimulator to fake a failure with a specific HTTP status
 * (400, 404, 500 or 503). GlobalExceptionHandler turns it into a proper error response.
 */
public class SimulatedApiException extends RuntimeException {

    private final HttpStatus status;

    public SimulatedApiException(HttpStatus status, String message) {
        super(message);
        this.status = status;
    }

    public HttpStatus getStatus() {
        return status;
    }
}
