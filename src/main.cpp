#include <iostream>
#include <cstring>
#include "flight/altitude.h"
#include "flight/flight.h"
#include "flight/health.h"
#include "preparation/preparation.h"
#include "preparation/fuel.h"
#include "preparation/diagnostics.h"
#include "preparation/power.h"
#include "preparation/navigation.h"
#include "preparation/communications.h"
#include "payload/payload.h"
#include "mission/mission.h"
#include "config/config.h"
#include "telemetry/telemetry.h"
#include "deployment/deployment.h"

namespace
{
    /**
     * @brief Prints "<label>: PASS" or "<label>: FAIL" to standard output.
     * @param label Text identifying what was checked.
     * @param passed Result to report.
     */
    void printResult(const char* label, bool passed)
    {
        std::cout << label << ": " << (passed ? "PASS" : "FAIL") << "\n";
    }

    /**
     * @brief Runs one named module in isolation and prints its result.
     *
     * Lets the dashboard (or anyone at the command line) exercise a single
     * check or phase directly, outside the full mission sequence.
     *
     * @param module Module name: one of "fuel", "diagnostics", "power",
     * "navigation", "communications", "preparation", "deployment", "flight".
     * @param config Mission configuration to run the module against.
     * @return 0 if the module's result was a pass, 1 otherwise.
     */
    int runModule(const char* module, const MissionConfig& config)
    {
        if (std::strcmp(module, "fuel") == 0)
        {
            bool passed = checkFuel(config.fuelLevel);
            printResult("Fuel check", passed);
            return passed ? 0 : 1;
        }

        if (std::strcmp(module, "diagnostics") == 0)
        {
            bool passed = checkDiagnostics(config.diagnosticsOk);
            printResult("Diagnostics check", passed);
            return passed ? 0 : 1;
        }

        if (std::strcmp(module, "power") == 0)
        {
            BatteryPowerSource source(config.powerOk);
            bool passed = checkPower(source);
            printResult("Power check", passed);
            return passed ? 0 : 1;
        }

        if (std::strcmp(module, "navigation") == 0)
        {
            GpsNavigationSystem system(config.navigationOk);
            bool passed = checkNavigation(system);
            printResult("Navigation check", passed);
            return passed ? 0 : 1;
        }

        if (std::strcmp(module, "communications") == 0)
        {
            RadioCommunicationsLink link(config.communicationsOk);
            bool passed = checkCommunicationsLink(link);
            printResult("Communications check", passed);
            return passed ? 0 : 1;
        }

        if (std::strcmp(module, "preparation") == 0)
        {
            bool passed = prepareForFlight(config);
            printResult("Preparation", passed);
            return passed ? 0 : 1;
        }

        if (std::strcmp(module, "deployment") == 0)
        {
            bool passed = readyToDeploy(config);
            printResult("Deployment readiness", passed);
            return passed ? 0 : 1;
        }

        if (std::strcmp(module, "flight") == 0)
        {
            if (!hasValidDestination(config.destinationAltitude))
            {
                std::cout << "Destination altitude is missing or out of range.\n";
                return 1;
            }

            double altitude = 0;
            startFlight();
            while (altitude < config.destinationAltitude)
            {
                if (const char* fault = inFlightFault(config, altitude))
                {
                    std::cout << "In-flight fault: " << fault << " lost at altitude " << altitude << "\n";
                    return 1;
                }
                printAltitude(altitude);
                altitude = increaseAltitude(altitude, 1);
            }
            std::cout << "Reached destination altitude.\n";
            return 0;
        }

        std::cout << "Unknown module: " << module << "\n";
        return 1;
    }

    /**
     * @brief Runs the full mission state machine from Idle to completion.
     *
     * Runs the side effects (printing, running the real checks, logging
     * telemetry) that each MissionState requires, then asks step() for the
     * next state. Contains no mission logic itself - all decisions come
     * from step().
     *
     * @param config Mission configuration to run against.
     * @return 0 on a successful mission (PayloadReleased), 1 if the mission
     * ends in MissionState::Failed.
     */
    int runFullMission(const MissionConfig& config)
    {
        TelemetryLog telemetry("telemetry.db", "telemetry_data");

        MissionState state = MissionState::Idle;
        MissionState previousState = MissionState::Idle;
        double altitude = 0;
        bool prepReady = false;
        bool deploymentReady = false;
        bool flightHealthy = true;

        while (state != MissionState::PayloadReleased && state != MissionState::Failed)
        {
            telemetry.logState(state, altitude);

            if (state == MissionState::Flying && previousState != MissionState::Flying)
            {
                startFlight();
            }

            switch (state)
            {
                case MissionState::Preparing:
                    prepReady = prepareForFlight(config);
                    break;

                case MissionState::Flying:
                    if (const char* fault = inFlightFault(config, altitude))
                    {
                        std::cout << "In-flight fault: " << fault << " lost at altitude " << altitude << "\n";
                        flightHealthy = false;
                        break;
                    }
                    printAltitude(altitude);
                    altitude = increaseAltitude(altitude, 1);
                    break;

                case MissionState::DestinationReached:
                    std::cout << "Craft has reached destination!\n";
                    deploymentReady = readyToDeploy(config);
                    break;

                default:
                    break;
            }

            previousState = state;
            state = step(state, prepReady, altitude, config.destinationAltitude, deploymentReady, flightHealthy);
        }

        telemetry.logState(state, altitude);

        if (state == MissionState::Failed)
        {
            std::cout << (flightHealthy ? "Aborting launch.\n" : "Aborting mission. Payload not released.\n");
            return 1;
        }

        releasePayload();
        return 0;
    }
}

/**
 * @brief Entry point. Dispatches to a single module or the full mission.
 *
 * With no arguments, runs the full mission (runFullMission). With one
 * argument, runs just that named module in isolation (runModule) instead -
 * this is what lets the dashboard exercise one check or phase at a time.
 *
 * @param argc Argument count.
 * @param argv argv[1], if present, names the module to run in isolation.
 * @return The called function's own exit code (0 success, 1 failure).
 */
int main(int argc, char* argv[])
{
    std::cout << "Craft standing by.\n";

    MissionConfig config = loadConfig("mission.cfg");
    config.print();

    if (argc > 1)
    {
        return runModule(argv[1], config);
    }

    return runFullMission(config);
}
