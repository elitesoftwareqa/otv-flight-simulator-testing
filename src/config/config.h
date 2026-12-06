#pragma once

/**
 * @brief Mission parameters read from a config file.
 *
 * Every field defaults to a "fail safe" value (0.0 / false) if the config
 * file can't be read or a line can't be parsed, so a missing or corrupt
 * config can never be silently treated as a successful one.
 */
struct MissionConfig
{
    double fuelLevel = 0.0;
    double destinationAltitude = 0.0;
    bool diagnosticsOk = false;
    bool powerOk = false;
    bool navigationOk = false;
    bool communicationsOk = false;

    // Fault injection: the altitude at which a system fails during flight. -1 means never.
    double powerFailAltitude = -1.0;
    double navigationFailAltitude = -1.0;
    double communicationsFailAltitude = -1.0;

    /**
     * @brief Prints every field to standard output, one per line.
     */
    void print() const;
};

/**
 * @brief Reads mission parameters from a simple key=value config file.
 *
 * Unrecognized keys are ignored. If the file can't be opened, every field
 * is returned at its fail-safe default instead. A malformed numeric value
 * leaves that one field at its fail-safe default rather than aborting the
 * whole parse.
 *
 * @param filename Path to the config file (e.g. "mission.cfg").
 * @return The parsed MissionConfig, or the all-fail-safe default if the
 * file couldn't be opened.
 */
MissionConfig loadConfig(const char* filename);
