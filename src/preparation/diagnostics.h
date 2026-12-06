#pragma once

/**
 * @brief Runs the instrumentation/hatch diagnostics check.
 *
 * Prints a status line, then passes diagnosticsOk straight through.
 *
 * @param diagnosticsOk Externally supplied diagnostics result (from MissionConfig).
 * @return diagnosticsOk, unchanged.
 */
bool checkDiagnostics(bool diagnosticsOk);
