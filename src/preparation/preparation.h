#pragma once

#include "config/config.h"

/**
 * @brief Highest destination altitude the mission will accept.
 */
constexpr double kMaxDestinationAltitude = 100000.0;

/**
 * @brief Decides whether a destination altitude is safe to fly to.
 * @param destinationAltitude Configured target altitude.
 * @return true if greater than 0.0 and no more than kMaxDestinationAltitude;
 * false otherwise, including for NaN.
 */
bool hasValidDestination(double destinationAltitude);

/**
 * @brief Runs the full pre-flight readiness review.
 *
 * Combines the fuel, diagnostics, power, navigation, and communications
 * checks with a destination altitude check. The mission may launch only if
 * every check passes.
 *
 * @param config Mission configuration supplying each check's real inputs.
 * @return true only if fuel, diagnostics, power, navigation,
 * communications, and the destination altitude all pass; false otherwise.
 */
bool prepareForFlight(const MissionConfig& config);
