#include "telemetry.h"
#include <sqlite3.h>
#include <filesystem>
#include <iostream>

namespace
{
    const char* stateName(MissionState state)
    {
        switch (state)
        {
            case MissionState::Idle:            return "Idle";
            case MissionState::Preparing:        return "Preparing";
            case MissionState::Flying:           return "Flying";
            case MissionState::DestinationReached: return "DestinationReached";
            case MissionState::PayloadReleased:  return "PayloadReleased";
            case MissionState::Failed:           return "Failed";
        }
        return "Unknown";
    }
}

TelemetryLog::TelemetryLog(const char* dbPath, const char* csvDir) : db(nullptr)
{
    if (csvDir != nullptr)
    {
        const std::filesystem::path folder(csvDir);
        std::error_code error;
        std::filesystem::create_directories(folder, error);

        // Each run replaces the files from the previous run.
        statesCsv.open(folder / "states.csv");
        readingsCsv.open(folder / "readings.csv");

        if (!statesCsv || !readingsCsv)
        {
            std::cout << "Failed to open telemetry CSV files in: " << csvDir << "\n";
        }

        statesCsv << "state,time_s\n";
        readingsCsv << "sensor,value,time_s\n";
    }

    if (sqlite3_open(dbPath, &db) != SQLITE_OK)
    {
        std::cout << "Failed to open telemetry database: " << sqlite3_errmsg(db) << "\n";
        return;
    }

    const char* createTable =
        "CREATE TABLE IF NOT EXISTS telemetry ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "state TEXT NOT NULL, "
        "altitude REAL NOT NULL, "
        "deployed TEXT NOT NULL);";

    if (sqlite3_exec(db, createTable, nullptr, nullptr, nullptr) != SQLITE_OK)
    {
        std::cout << "Failed to create telemetry table: " << sqlite3_errmsg(db) << "\n";
    }
}

TelemetryLog::~TelemetryLog()
{
    // Best effort: a destructor can't throw or return an error, and by the
    // time logState() finishes, every statement has already been finalized,
    // so sqlite3_close() failing here (SQLITE_BUSY) isn't expected. Report
    // it if it somehow still happens, since that's all a destructor can do.
    if (sqlite3_close(db) != SQLITE_OK)
    {
        std::cout << "Failed to close telemetry database: " << sqlite3_errmsg(db) << "\n";
    }
}

void TelemetryLog::logState(MissionState state, double altitude)
{
    // The simulation has no clock, so each logged step counts as one second.
    if (statesCsv.is_open() && readingsCsv.is_open())
    {
        statesCsv << stateName(state) << ',' << timeStep << '\n';
        readingsCsv << "altitude," << altitude << ',' << timeStep << '\n';
        readingsCsv << "deployed," << (state == MissionState::PayloadReleased ? "true" : "false")
                    << ',' << timeStep << '\n';
        ++timeStep;
    }

    const char* sql = "INSERT INTO telemetry (state, altitude, deployed) VALUES (?, ?, ?);";
    sqlite3_stmt* stmt = nullptr;

    if (sqlite3_prepare_v2(db, sql, -1, &stmt, nullptr) != SQLITE_OK)
    {
        std::cout << "Failed to prepare telemetry insert: " << sqlite3_errmsg(db) << "\n";
        return;
    }

    const char* name = stateName(state);
    const char* deployed = (state == MissionState::PayloadReleased) ? "true" : "false";

    // SQLITE_STATIC is correct here, not SQLITE_TRANSIENT: both name and
    // deployed point at static string literals with program lifetime, so
    // SQLite never needs to copy them.
    bool bindsOk = sqlite3_bind_text(stmt, 1, name, -1, SQLITE_STATIC) == SQLITE_OK;
    bindsOk = bindsOk && sqlite3_bind_double(stmt, 2, altitude) == SQLITE_OK;
    bindsOk = bindsOk && sqlite3_bind_text(stmt, 3, deployed, -1, SQLITE_STATIC) == SQLITE_OK;

    if (!bindsOk)
    {
        std::cout << "Failed to bind telemetry values: " << sqlite3_errmsg(db) << "\n";
        sqlite3_finalize(stmt);
        return;
    }

    if (sqlite3_step(stmt) != SQLITE_DONE)
    {
        std::cout << "Failed to write telemetry row: " << sqlite3_errmsg(db) << "\n";
    }

    sqlite3_finalize(stmt);
}
