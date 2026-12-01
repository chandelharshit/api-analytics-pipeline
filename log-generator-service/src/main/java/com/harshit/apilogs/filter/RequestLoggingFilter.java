package com.harshit.apilogs.filter;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;
import org.springframework.web.servlet.HandlerMapping;

import java.io.IOException;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.UUID;

import static net.logstash.logback.argument.StructuredArguments.kv;

/**
 * THE most important class: writes one JSON access-log line for EVERY request.
 *
 * Why a filter (not logging inside each controller)?
 *   - One place for all logging -> no endpoint can forget to log.
 *   - It wraps the whole request, so latency includes everything Spring does.
 *   - Same idea used by real API gateways / observability tools.
 *
 * Output (one line per request, written to logs/api-logs.json):
 * {"timestamp":"...","requestId":"...","method":"POST","endpoint":"/api/payments",
 *  "status":500,"latencyMs":1240,"userId":"u_1042"}
 */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE) // run first, so it measures the full request
public class RequestLoggingFilter extends OncePerRequestFilter {

    // Dedicated logger name -> logback-spring.xml routes ONLY these events to the JSON file
    private static final Logger ACCESS_LOG = LoggerFactory.getLogger("API_ACCESS");

    private static final String REQUEST_ID_HEADER = "X-Request-Id";
    private static final String USER_ID_HEADER = "X-User-Id";

    @Override
    protected void doFilterInternal(HttpServletRequest request,
                                    HttpServletResponse response,
                                    FilterChain chain) throws ServletException, IOException {

        // 1. Capture request start (wall-clock for the log, nanoTime for accurate duration)
        // Truncated to milliseconds so the format matches the Python history data
        Instant startedAt = Instant.now().truncatedTo(ChronoUnit.MILLIS);
        long startNanos = System.nanoTime();

        // 2. Request id: reuse the caller's if given (tracing across services), else generate one
        String requestId = headerOrDefault(request, REQUEST_ID_HEADER, UUID.randomUUID().toString());
        response.setHeader(REQUEST_ID_HEADER, requestId);

        // 3. User id: JMeter sends this header; plain curl calls become "anonymous"
        String userId = headerOrDefault(request, USER_ID_HEADER, "anonymous");

        Integer statusOverride = null;
        try {
            // 4. Let the request run through Spring (controller, exception handler, ...)
            chain.doFilter(request, response);
        } catch (Exception ex) {
            // Exception escaped Spring's handlers -> container will return 500
            statusOverride = 500;
            throw ex;
        } finally {
            // 5. finally = failed requests get logged too (errors are what we want to analyze)
            long latencyMs = (System.nanoTime() - startNanos) / 1_000_000;
            int status = statusOverride != null ? statusOverride : response.getStatus();

            ACCESS_LOG.info("api_request",
                    kv("timestamp", startedAt.toString()),   // ISO-8601 UTC, e.g. 2026-12-02T14:05:31.512Z
                    kv("requestId", requestId),
                    kv("method", request.getMethod()),
                    kv("endpoint", resolveEndpointPattern(request)),
                    kv("status", status),
                    kv("latencyMs", latencyMs),
                    kv("userId", userId));
        }
    }

    /**
     * Returns the route PATTERN ("/api/users/{id}") instead of the raw URL ("/api/users/42").
     *
     * This avoids HIGH CARDINALITY: with raw URLs, every user id would count as a separate
     * endpoint and "group by endpoint" in the pipeline would be useless.
     * Spring stores the matched pattern as a request attribute after routing.
     */
    private String resolveEndpointPattern(HttpServletRequest request) {
        Object pattern = request.getAttribute(HandlerMapping.BEST_MATCHING_PATTERN_ATTRIBUTE);
        if (pattern != null && !"/**".equals(pattern.toString())) {
            return pattern.toString();
        }
        return "UNMATCHED"; // unknown route (404) - grouped together instead of one row per URL
    }

    private String headerOrDefault(HttpServletRequest request, String name, String fallback) {
        String value = request.getHeader(name);
        return (value == null || value.isBlank()) ? fallback : value;
    }
}
