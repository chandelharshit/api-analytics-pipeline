package com.harshit.apilogs.simulation;

import com.harshit.apilogs.exception.SimulatedApiException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;

import java.util.concurrent.ThreadLocalRandom;

/**
 * Makes each endpoint behave like a real service: random latency + random failures.
 *
 * The numbers are chosen on purpose so the analysis later finds clear patterns:
 *   - /api/payments  -> slowest endpoint, highest error rate
 *   - /api/search    -> usually fast, but 5% of calls take 2-4 seconds (tail-latency spikes)
 *   - /api/products  -> fast and reliable (the "healthy" baseline)
 *
 * Kept in one class so controllers stay clean (separation of concerns).
 */
@Component
public class BehaviorSimulator {

    /** Latency + failure profile for one endpoint. */
    public enum Profile {
        //          minMs  maxMs  spikeChance spikeMin spikeMax  failRate  failStatus
        PRODUCTS(     20,    80,  0.00,       0,       0,        0.01,     HttpStatus.INTERNAL_SERVER_ERROR),
        USERS(        30,   100,  0.00,       0,       0,        0.05,     HttpStatus.NOT_FOUND),
        ORDERS(      100,   300,  0.00,       0,       0,        0.04,     HttpStatus.BAD_REQUEST),
        PAYMENTS(    300,  1500,  0.00,       0,       0,        0.08,     HttpStatus.INTERNAL_SERVER_ERROR),
        SEARCH(       40,   120,  0.05,    2000,    4000,        0.02,     HttpStatus.SERVICE_UNAVAILABLE);

        final int minMs;
        final int maxMs;
        final double spikeChance;
        final int spikeMinMs;
        final int spikeMaxMs;
        final double failRate;
        final HttpStatus failStatus;

        Profile(int minMs, int maxMs, double spikeChance, int spikeMinMs, int spikeMaxMs,
                double failRate, HttpStatus failStatus) {
            this.minMs = minMs;
            this.maxMs = maxMs;
            this.spikeChance = spikeChance;
            this.spikeMinMs = spikeMinMs;
            this.spikeMaxMs = spikeMaxMs;
            this.failRate = failRate;
            this.failStatus = failStatus;
        }
    }

    /**
     * Call at the start of every endpoint.
     * Sleeps for a realistic duration, then may throw a SimulatedApiException.
     */
    public void simulate(Profile profile) {
        ThreadLocalRandom random = ThreadLocalRandom.current();

        // 1. Latency: either a rare spike or a normal value inside the endpoint's range
        long delayMs;
        if (random.nextDouble() < profile.spikeChance) {
            delayMs = random.nextLong(profile.spikeMinMs, profile.spikeMaxMs + 1);
        } else {
            delayMs = random.nextLong(profile.minMs, profile.maxMs + 1);
        }
        sleep(delayMs);

        // 2. Failure: throw if the random number falls under the failure rate
        if (random.nextDouble() < profile.failRate) {
            throw new SimulatedApiException(profile.failStatus,
                    "Simulated " + profile.failStatus.value() + " for " + profile.name());
        }
    }

    private void sleep(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt(); // restore interrupt flag (good practice)
        }
    }
}
