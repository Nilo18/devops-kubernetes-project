package com.kubernetes.health;

import java.nio.file.Files;
import java.nio.file.Path;
import org.springframework.boot.availability.ApplicationAvailability;
import org.springframework.boot.availability.LivenessState;
import org.springframework.boot.availability.ReadinessState;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
class HealthController {
    private final ApplicationAvailability availability;

    HealthController(ApplicationAvailability availability) {
        this.availability = availability;
    }

    @GetMapping("/")
    String home() {
        return "Hello from " + System.getenv().getOrDefault("HOSTNAME", "local");
    }

    @GetMapping("/health/live")
    ResponseEntity<String> live() {
        return status(availability.getLivenessState() == LivenessState.CORRECT);
    }

    @GetMapping("/health/ready")
    ResponseEntity<String> ready() {
        return status(availability.getReadinessState() == ReadinessState.ACCEPTING_TRAFFIC
                && Files.notExists(Path.of(System.getProperty("java.io.tmpdir"), "health15-drain")));
    }

    private ResponseEntity<String> status(boolean healthy) {
        return healthy ? ResponseEntity.ok("UP") : ResponseEntity.status(503).body("DOWN");
    }
}
