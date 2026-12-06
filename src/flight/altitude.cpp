#include "altitude.h"
#include <iostream>

double increaseAltitude(double currentAltitude, double increaseCount)
{
    return currentAltitude + increaseCount;
}

void printAltitude(double altitude)
{
    std::cout << "Altitude: " << altitude << "\n";
}

double decreaseAltitude(double currentAltitude, double decreaseCount)
{
    return currentAltitude - decreaseCount;
}
