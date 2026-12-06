#pragma once

/**
 * @brief Computes altitude after a positive climb.
 * @param currentAltitude Altitude before the climb.
 * @param increaseCount Amount to climb by.
 * @return The new altitude (currentAltitude + increaseCount).
 */
double increaseAltitude(double currentAltitude, double increaseCount);

/**
 * @brief Computes altitude after a descent.
 * @param currentAltitude Altitude before the descent.
 * @param decreaseCount Amount to descend by.
 * @return The new altitude (currentAltitude - decreaseCount).
 */
double decreaseAltitude(double currentAltitude, double decreaseCount);

/**
 * @brief Prints the current altitude to standard output.
 * @param altitude Altitude to report.
 */
void printAltitude(double altitude);
