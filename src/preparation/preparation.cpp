#include "preparation.h"
#include "fuel.h"
#include "diagnostics.h"
#include "power.h"
#include "navigation.h"
#include "communications.h"
#include <iostream>

bool hasValidDestination(double destinationAltitude)
{
    // Both comparisons are false for NaN, so NaN is rejected.
    return destinationAltitude > 0.0 && destinationAltitude <= kMaxDestinationAltitude;
}

bool prepareForFlight(const MissionConfig& config)
{
    bool fuelLoaded = checkFuel(config.fuelLevel);
    bool diagnosticsPassed = checkDiagnostics(config.diagnosticsOk);
    BatteryPowerSource batterySource(config.powerOk);
    bool powerOnline = checkPower(batterySource);
    GpsNavigationSystem gpsSystem(config.navigationOk);
    bool navigationLocked = checkNavigation(gpsSystem);
    RadioCommunicationsLink radioLink(config.communicationsOk);
    bool communicationsLinked = checkCommunicationsLink(radioLink);

    bool destinationValid = hasValidDestination(config.destinationAltitude);
    if (!destinationValid)
    {
        std::cout << "Destination altitude is missing or out of range.\n";
    }

    bool ready = destinationValid && fuelLoaded && diagnosticsPassed && powerOnline && navigationLocked && communicationsLinked;

    if (ready)
    {
        std::cout << "Craft is ready.\n";
    }
    else
    {
        std::cout << "Craft is NOT ready.\n";
    }

    return ready;
}
