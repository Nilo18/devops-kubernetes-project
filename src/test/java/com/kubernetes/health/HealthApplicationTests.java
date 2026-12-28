package com.kubernetes.health;

import org.junit.jupiter.api.Test;
import org.springframework.boot.availability.ApplicationAvailability;
import org.springframework.boot.availability.LivenessState;
import org.springframework.boot.availability.ReadinessState;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.*;

class HealthApplicationTests {
    @Test
    void refusingTrafficDoesNotMeanDead() {
        var state = mock(ApplicationAvailability.class);
        var controller = new HealthController(state);
        when(state.getLivenessState()).thenReturn(LivenessState.CORRECT);
        when(state.getReadinessState()).thenReturn(ReadinessState.REFUSING_TRAFFIC);
        assertEquals(503, controller.ready().getStatusCode().value());
        assertEquals(200, controller.live().getStatusCode().value());
        when(state.getLivenessState()).thenReturn(LivenessState.BROKEN);
        assertEquals(503, controller.live().getStatusCode().value());
    }
}
