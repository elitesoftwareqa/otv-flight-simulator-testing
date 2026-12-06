#include "config.h"
#include <fstream>
#include <iostream>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <cstddef>
#include <limits>

namespace
{
    constexpr std::size_t kMaxLineLength = 128;
    constexpr std::size_t kMaxFieldLength = 64;

    bool parseBool(const char* value)
    {
        return std::strcmp(value, "true") == 0;
    }

    // Splits "key=value\n" into two fixed-size, null-terminated buffers.
    // Leaves key empty if the line has no '=' at all.
    void splitLine(const char* line, char* key, char* value)
    {
        key[0] = '\0';
        value[0] = '\0';

        const char* equalsSign = std::strchr(line, '=');
        if (equalsSign == nullptr)
        {
            return;
        }

        std::size_t keyLength = static_cast<std::size_t>(equalsSign - line);
        if (keyLength >= kMaxFieldLength)
        {
            keyLength = kMaxFieldLength - 1;
        }
        std::strncpy(key, line, keyLength);
        key[keyLength] = '\0';

        std::strncpy(value, equalsSign + 1, kMaxFieldLength - 1);
        value[kMaxFieldLength - 1] = '\0';

        std::size_t valueLength = std::strlen(value);
        while (valueLength > 0 && (value[valueLength - 1] == '\n' || value[valueLength - 1] == '\r'))
        {
            value[--valueLength] = '\0';
        }
    }

    // Parses value as a double. Leaves field unchanged unless the whole value
    // is one finite number: "nan", "inf" and "100abc" are all rejected.
    void parseDouble(const char* value, double& field)
    {
        char* parseEnd = nullptr;
        double parsed = std::strtod(value, &parseEnd);
        if (parseEnd != value && *parseEnd == '\0' && std::isfinite(parsed))
        {
            field = parsed;
        }
    }

    void applyKeyValue(const char* key, const char* value, MissionConfig& config)
    {
        if (std::strcmp(key, "fuelLevel") == 0)
        {
            parseDouble(value, config.fuelLevel);
        }
        else if (std::strcmp(key, "destinationAltitude") == 0)
        {
            parseDouble(value, config.destinationAltitude);
        }
        else if (std::strcmp(key, "powerFailAltitude") == 0)
        {
            parseDouble(value, config.powerFailAltitude);
        }
        else if (std::strcmp(key, "navigationFailAltitude") == 0)
        {
            parseDouble(value, config.navigationFailAltitude);
        }
        else if (std::strcmp(key, "communicationsFailAltitude") == 0)
        {
            parseDouble(value, config.communicationsFailAltitude);
        }
        else if (std::strcmp(key, "diagnosticsOk") == 0)
        {
            config.diagnosticsOk = parseBool(value);
        }
        else if (std::strcmp(key, "powerOk") == 0)
        {
            config.powerOk = parseBool(value);
        }
        else if (std::strcmp(key, "navigationOk") == 0)
        {
            config.navigationOk = parseBool(value);
        }
        else if (std::strcmp(key, "communicationsOk") == 0)
        {
            config.communicationsOk = parseBool(value);
        }
    }
}

MissionConfig loadConfig(const char* filename)
{
    MissionConfig config{0.0, 0.0, false, false, false, false};

    std::ifstream file(filename);
    if (!file)
    {
        std::cout << "Could not open " << filename << "\n";
        return config;
    }

    char line[kMaxLineLength];

    while (true)
    {
        file.getline(line, kMaxLineLength);

        // A line that didn't fit in the buffer sets failbit without
        // setting eofbit. Discard the rest of that one line and keep
        // reading, instead of silently abandoning the rest of the file.
        if (file.fail() && !file.eof())
        {
            std::cout << "Config line too long, skipping\n";
            file.clear();
            file.ignore(std::numeric_limits<std::streamsize>::max(), '\n');
            continue;
        }

        if (line[0] != '\0')
        {
            char key[kMaxFieldLength];
            char value[kMaxFieldLength];
            splitLine(line, key, value);

            if (key[0] != '\0')
            {
                applyKeyValue(key, value, config);
            }
        }

        if (file.eof())
        {
            break;
        }
    }

    return config;
}

void MissionConfig::print() const
{
    std::cout << std::boolalpha;
    std::cout << "fuelLevel: " << fuelLevel << "\n";
    std::cout << "destinationAltitude: " << destinationAltitude << "\n";
    std::cout << "diagnosticsOk: " << diagnosticsOk << "\n";
    std::cout << "powerOk: " << powerOk << "\n";
    std::cout << "navigationOk: " << navigationOk << "\n";
    std::cout << "communicationsOk: " << communicationsOk << "\n";
}
