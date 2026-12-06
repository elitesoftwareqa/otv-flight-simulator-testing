#pragma once

/**
 * @brief The mission's current phase.
 *
 * PayloadReleased and Failed are terminal: step() never leaves either
 * one once entered.
 */
enum class MissionState
{
    Idle,
    Preparing,
    Flying,
    DestinationReached,
    PayloadReleased,
    Failed
};

/**
 * @brief Pure transition function for the mission state machine.
 *
 * Decides the next MissionState from the current one and the relevant
 * inputs. Performs no I/O and has no side effects, so it can be tested
 * in isolation from the real checks, printing, and hardware it stands in
 * for.
 *
 * @param current Current mission state.
 * @param prepReady Result of prepareForFlight(); only consulted from Preparing.
 * @param altitude Current altitude; only consulted from Flying.
 * @param destinationAltitude Altitude that counts as having arrived; only
 * consulted from Flying.
 * @param deploymentReady Result of readyToDeploy(); only consulted from
 * DestinationReached.
 * @param flightHealthy False if a system failed in flight; only consulted from
 * Flying, where it aborts the mission.
 * @return The next MissionState.
 */
MissionState step(MissionState current, bool prepReady, double altitude, double destinationAltitude, bool deploymentReady, bool flightHealthy = true);
