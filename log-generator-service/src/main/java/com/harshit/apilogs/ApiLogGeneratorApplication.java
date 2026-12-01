package com.harshit.apilogs;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * Entry point.
 *
 * This app is a FAKE e-commerce backend. It has no database and no real business logic.
 * Its only job is to behave like a real API (slow parts, failures, latency spikes)
 * and write one structured JSON log line per request to logs/api-logs.json.
 *
 * That log file is the raw input (Bronze layer) for the Databricks pipeline.
 */
@SpringBootApplication
public class ApiLogGeneratorApplication {

    public static void main(String[] args) {
        SpringApplication.run(ApiLogGeneratorApplication.class, args);
    }
}
