#include "health.h"

namespace
{
    bool hasFailed(double failAltitude, double altitude)
    {
        return failAltitude >= 0.0 && altitude >= failAltitude;
    }
}

const char* inFlightFault(const MissionConfig& config, double altitude)
{
    if (hasFailed(config.powerFailAltitude, altitude))
    {
        return "power";
    }
    if (hasFailed(config.navigationFailAltitude, altitude))
    {
        return "navigation";
    }
    if (hasFailed(config.communicationsFailAltitude, altitude))
    {
        return "communications";
    }
    return nullptr;
}
