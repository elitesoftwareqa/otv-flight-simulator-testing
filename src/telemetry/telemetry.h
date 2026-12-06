#pragma once

#include "mission/mission.h"
#include <fstream>

struct sqlite3;

/**
 * @brief Writes one row per mission state/altitude to a real SQLite database.
 *
 * Opens (creating if necessary) the database on construction and closes it
 * on destruction; callers never need to close it manually.
 */
class TelemetryLog
{
public:
    /**
     * @brief Opens dbPath, creating the telemetry table if it doesn't exist.
     * @param dbPath Path to the SQLite database file.
     * @param csvDir If given, also write states.csv and readings.csv here.
     */
    explicit TelemetryLog(const char* dbPath, const char* csvDir = nullptr);

    /**
     * @brief Closes the underlying database connection.
     */
    ~TelemetryLog();

    /**
     * @brief Inserts one telemetry row.
     *
     * The deployed column is derived from state: true only when state is
     * MissionState::PayloadReleased.
     *
     * @param state Mission state at the time of logging.
     * @param altitude Altitude at the time of logging.
     */
    void logState(MissionState state, double altitude);

private:
    sqlite3* db;
    std::ofstream statesCsv;
    std::ofstream readingsCsv;
    int timeStep = 0;
};
