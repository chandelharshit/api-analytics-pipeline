package com.harshit.apilogs.controller;

import com.harshit.apilogs.simulation.BehaviorSimulator;
import com.harshit.apilogs.simulation.BehaviorSimulator.Profile;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Five fake e-commerce endpoints.
 *
 * Each one: (1) asks the simulator to add latency / maybe fail, (2) returns small dummy JSON.
 * Responses don't matter - the access logs written by RequestLoggingFilter are the real output.
 */
@RestController
@RequestMapping("/api")
public class ApiController {

    private final BehaviorSimulator simulator;

    public ApiController(BehaviorSimulator simulator) {
        this.simulator = simulator;
    }

    /** Fast, reliable endpoint - the healthy baseline. */
    @GetMapping("/products")
    public List<Map<String, Object>> getProducts() {
        simulator.simulate(Profile.PRODUCTS);
        return List.of(
                Map.of("id", 1, "name", "Keyboard", "price", 2499),
                Map.of("id", 2, "name", "Mouse", "price", 799)
        );
    }

    /**
     * Path variable endpoint. The logging filter records it as "/api/users/{id}",
     * NOT "/api/users/42" - otherwise every user id would look like a different endpoint.
     */
    @GetMapping("/users/{id}")
    public Map<String, Object> getUser(@PathVariable String id) {
        simulator.simulate(Profile.USERS);
        return Map.of("id", id, "name", "User " + id, "tier", "GOLD");
    }

    /** Medium latency, occasional 400 (bad order data). */
    @PostMapping("/orders")
    @ResponseStatus(HttpStatus.CREATED)
    public Map<String, Object> createOrder() {
        simulator.simulate(Profile.ORDERS);
        return Map.of("orderId", UUID.randomUUID().toString(), "status", "CREATED");
    }

    /** Slowest endpoint with the highest error rate (like a real payment gateway call). */
    @PostMapping("/payments")
    public Map<String, Object> makePayment() {
        simulator.simulate(Profile.PAYMENTS);
        return Map.of("paymentId", UUID.randomUUID().toString(), "status", "SUCCESS");
    }

    /** Usually fast, but has rare 2-4 second spikes (tail latency). */
    @GetMapping("/search")
    public Map<String, Object> search(@RequestParam(defaultValue = "laptop") String q) {
        simulator.simulate(Profile.SEARCH);
        return Map.of("query", q, "results", 42);
    }
}
