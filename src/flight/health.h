#pragma once

#include "config/config.h"

/**
 * @brief Reports which system, if any, has failed by this altitude.
 * @param config Mission configuration, including the injected fault altitudes.
 * @param altitude Current altitude.
 * @return The failed system's name, or nullptr if all systems are healthy.
 */
const char* inFlightFault(const MissionConfig& config, double altitude);
