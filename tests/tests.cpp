#include <gtest/gtest.h>
#include <gmock/gmock.h>
#include "flight/altitude.h"
#include "flight/health.h"
#include "preparation/diagnostics.h"
#include "preparation/communications.h"
#include "preparation/power.h"
#include "preparation/navigation.h"
#include "preparation/preparation.h"
#include "config/config.h"
#include "mission/mission.h"
#include "preparation/fuel.h"
#include "telemetry/telemetry.h"
#include "deployment/deployment.h"
#include <sqlite3.h>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <filesystem>
#include <sys/wait.h>

// ===========================================================================
// Unit tests
// Each test isolates one function. Mocks stand in for real dependencies so
// nothing outside the function under test can affect the result.
// ===========================================================================

// Priority: P2
// Entry: altitude = 0, increaseCount = 1
// Exit: returns 1
TEST(IncreaseAltitude, AddsIncreaseCountToCurrentAltitude)
{
    EXPECT_DOUBLE_EQ(increaseAltitude(0, 1), 1);
}

// Priority: P2
// Entry: altitude = 10, increaseCount = -4
// Exit: returns 6
TEST(IncreaseAltitude, HandlesNegativeIncrease)
{
    EXPECT_DOUBLE_EQ(increaseAltitude(10, -4), 6);
}

// Priority: P2
// Entry: altitude = 10, decreaseCount = 4
// Exit: returns 6
TEST(DecreaseAltitude, SubtractsDecreaseCountFromCurrentAltitude)
{
    EXPECT_DOUBLE_EQ(decreaseAltitude(10, 4), 6);
}

// Priority: P2
// Entry: altitude = 10, decreaseCount = -4
// Exit: returns 14
TEST(DecreaseAltitude, HandlesNegativeDecrease)
{
    EXPECT_DOUBLE_EQ(decreaseAltitude(10, -4), 14);
}

// Priority: P1
// Entry: current state is Idle
// Exit: next state is Preparing
TEST(Step, IdleAlwaysMovesToPreparing)
{
    EXPECT_EQ(step(MissionState::Idle, false, 0, 1000, false), MissionState::Preparing);
}

// Priority: P0 - this is the launch go/no-go gate
// Entry: current state is Preparing, prepReady = true
// Exit: next state is Flying
TEST(Step, PreparingMovesToFlyingWhenReady)
{
    EXPECT_EQ(step(MissionState::Preparing, true, 0, 1000, false), MissionState::Flying);
}

// Priority: P0 - must never launch when prep failed
// Entry: current state is Preparing, prepReady = false
// Exit: next state is Failed
TEST(Step, PreparingMovesToFailedWhenNotReady)
{
    EXPECT_EQ(step(MissionState::Preparing, false, 0, 1000, false), MissionState::Failed);
}

// Priority: P1
// Entry: current state is Flying, altitude = 999, destinationAltitude = 1000
// Exit: next state stays Flying
TEST(Step, FlyingStaysFlyingBelowDestinationAltitude)
{
    EXPECT_EQ(step(MissionState::Flying, true, 999, 1000, false), MissionState::Flying);
}

// Priority: P0 - this is the mission's core success condition
// Entry: current state is Flying, altitude = 1000, destinationAltitude = 1000
// Exit: next state is DestinationReached
TEST(Step, FlyingReachesDestinationAtTargetAltitude)
{
    EXPECT_EQ(step(MissionState::Flying, true, 1000, 1000, false), MissionState::DestinationReached);
}

// Priority: P0 - the deployment go/no-go gate
// Entry: current state is DestinationReached, deploymentReady = true
// Exit: next state is PayloadReleased
TEST(Step, DestinationReachedMovesToPayloadReleasedWhenDeploymentIsReady)
{
    EXPECT_EQ(step(MissionState::DestinationReached, true, 1000, 1000, true), MissionState::PayloadReleased);
}

// Priority: P0 - must never deploy when systems aren't actually ready
// Entry: current state is DestinationReached, deploymentReady = false
// Exit: next state is Failed
TEST(Step, DestinationReachedMovesToFailedWhenDeploymentIsNotReady)
{
    EXPECT_EQ(step(MissionState::DestinationReached, true, 1000, 1000, false), MissionState::Failed);
}

// Priority: P1
// Entry: current state is PayloadReleased
// Exit: next state stays PayloadReleased
TEST(Step, PayloadReleasedIsTerminal)
{
    EXPECT_EQ(step(MissionState::PayloadReleased, true, 1000, 1000, true), MissionState::PayloadReleased);
}

// Priority: P1
// Entry: current state is Failed
// Exit: next state stays Failed
TEST(Step, FailedIsTerminal)
{
    EXPECT_EQ(step(MissionState::Failed, false, 0, 1000, false), MissionState::Failed);
}

// Priority: P1 - the happy-path twin of the P0 empty-tank test below
// Entry: fuelLevel = 100.0
// Exit: returns true
TEST(HasFuel, TrueWhenTankHasFuel)
{
    EXPECT_TRUE(hasFuel(100.0));
}

// Priority: P0 - must never report fuel when there is none
// Entry: fuelLevel = 0.0
// Exit: returns false
TEST(HasFuel, FalseWhenTankIsEmpty)
{
    EXPECT_FALSE(hasFuel(0.0));
}

// Priority: P2 - edge case, not a realistic flight scenario
// Entry: fuelLevel = -5.0
// Exit: returns false
TEST(HasFuel, FalseWhenTankIsNegative)
{
    EXPECT_FALSE(hasFuel(-5.0));
}

/**
 * @brief Test double for CommunicationsLink.
 *
 * Records every call to isLinked() so a test can assert it was called the
 * expected number of times, and scripts its return value per test case.
 */
class MockCommunicationsLink : public CommunicationsLink
{
public:
    MOCK_METHOD(bool, isLinked, (), (override));
};

// Priority: P1
// Entry: mock isLinked() set to return true, expected to be called exactly once
// Exit: checkCommunicationsLink returns true, and isLinked() was called exactly once
TEST(CheckCommunicationsLink, ReturnsTrueWhenLinkIsUp)
{
    MockCommunicationsLink mockLink;
    EXPECT_CALL(mockLink, isLinked()).Times(1).WillOnce(::testing::Return(true));

    EXPECT_TRUE(checkCommunicationsLink(mockLink));
}

// Priority: P1
// Entry: mock isLinked() set to return false, expected to be called exactly once
// Exit: checkCommunicationsLink returns false, and isLinked() was called exactly once
TEST(CheckCommunicationsLink, ReturnsFalseWhenLinkIsDown)
{
    MockCommunicationsLink mockLink;
    EXPECT_CALL(mockLink, isLinked()).Times(1).WillOnce(::testing::Return(false));

    EXPECT_FALSE(checkCommunicationsLink(mockLink));
}

/**
 * @brief Test double for PowerSource.
 *
 * Records every call to isOnline() so a test can assert it was called the
 * expected number of times, and scripts its return value per test case.
 */
class MockPowerSource : public PowerSource
{
public:
    MOCK_METHOD(bool, isOnline, (), (override));
};

// Priority: P1
// Entry: mock isOnline() set to return true, expected to be called exactly once
// Exit: checkPower returns true, and isOnline() was called exactly once
TEST(CheckPower, ReturnsTrueWhenPowerIsOnline)
{
    MockPowerSource mockSource;
    EXPECT_CALL(mockSource, isOnline()).Times(1).WillOnce(::testing::Return(true));

    EXPECT_TRUE(checkPower(mockSource));
}

// Priority: P1
// Entry: mock isOnline() set to return false, expected to be called exactly once
// Exit: checkPower returns false, and isOnline() was called exactly once
TEST(CheckPower, ReturnsFalseWhenPowerIsOffline)
{
    MockPowerSource mockSource;
    EXPECT_CALL(mockSource, isOnline()).Times(1).WillOnce(::testing::Return(false));

    EXPECT_FALSE(checkPower(mockSource));
}

/**
 * @brief Test double for NavigationSystem.
 *
 * Records every call to isLocked() so a test can assert it was called the
 * expected number of times, and scripts its return value per test case.
 */
class MockNavigationSystem : public NavigationSystem
{
public:
    MOCK_METHOD(bool, isLocked, (), (override));
};

// Priority: P1
// Entry: mock isLocked() set to return true, expected to be called exactly once
// Exit: checkNavigation returns true, and isLocked() was called exactly once
TEST(CheckNavigation, ReturnsTrueWhenLockIsAcquired)
{
    MockNavigationSystem mockSystem;
    EXPECT_CALL(mockSystem, isLocked()).Times(1).WillOnce(::testing::Return(true));

    EXPECT_TRUE(checkNavigation(mockSystem));
}

// Priority: P1
// Entry: mock isLocked() set to return false, expected to be called exactly once
// Exit: checkNavigation returns false, and isLocked() was called exactly once
TEST(CheckNavigation, ReturnsFalseWhenLockIsLost)
{
    MockNavigationSystem mockSystem;
    EXPECT_CALL(mockSystem, isLocked()).Times(1).WillOnce(::testing::Return(false));

    EXPECT_FALSE(checkNavigation(mockSystem));
}

// Priority: P0 - must fail safe, not fail unsafe, when config can't be read
// Entry: filename points to a file that does not exist
// Exit: every field in the returned config is the all-failed default (0.0/0.0/false,false,false,false)
TEST(LoadConfig, ReturnsSafeDefaultsWhenFileIsMissing)
{
    MissionConfig config = loadConfig("this_file_does_not_exist.cfg");

    EXPECT_DOUBLE_EQ(config.fuelLevel, 0.0);
    EXPECT_DOUBLE_EQ(config.destinationAltitude, 0.0);
    EXPECT_FALSE(config.diagnosticsOk);
    EXPECT_FALSE(config.powerOk);
    EXPECT_FALSE(config.navigationOk);
    EXPECT_FALSE(config.communicationsOk);
}

// Priority: P0 - an unusable target must never pass the launch gate
// Entry: 0.0, -1.0, NaN, infinity, and a value above kMaxDestinationAltitude
// Exit: returns false for each
TEST(HasValidDestination, FalseForUnusableAltitudes)
{
    EXPECT_FALSE(hasValidDestination(0.0));
    EXPECT_FALSE(hasValidDestination(-1.0));
    EXPECT_FALSE(hasValidDestination(std::nan("")));
    EXPECT_FALSE(hasValidDestination(HUGE_VAL));
    EXPECT_FALSE(hasValidDestination(kMaxDestinationAltitude + 1.0));
}

// Priority: P1
// Entry: 1.0 and exactly kMaxDestinationAltitude
// Exit: returns true for each
TEST(HasValidDestination, TrueWithinRange)
{
    EXPECT_TRUE(hasValidDestination(1.0));
    EXPECT_TRUE(hasValidDestination(kMaxDestinationAltitude));
}

// ===========================================================================
// Integration tests
// Exercise multiple real pieces wired together, with no mocks, to check the
// wiring between them rather than any one piece alone.
// ===========================================================================

// Priority: P0 - proves the real safety-check wiring works at all
// Entry: a real MissionConfig with every check set to true
// Exit: prepareForFlight returns true
TEST(PrepareForFlightIntegration, ReturnsTrueWhenEveryRealCheckPasses)
{
    MissionConfig config{100.0, 1000.0, true, true, true, true};

    EXPECT_TRUE(prepareForFlight(config));
}

// Priority: P0 - proves a real empty tank actually blocks the mission
// Entry: a real MissionConfig with fuelLevel = 0.0, every other check true
// Exit: prepareForFlight returns false
TEST(PrepareForFlightIntegration, ReturnsFalseWhenFuelIsEmpty)
{
    MissionConfig config{0.0, 1000.0, true, true, true, true};

    EXPECT_FALSE(prepareForFlight(config));
}

// Priority: P0 - proves a real diagnostics failure actually blocks the mission
// Entry: a real MissionConfig with diagnosticsOk = false, every other check true
// Exit: prepareForFlight returns false
TEST(PrepareForFlightIntegration, ReturnsFalseWhenDiagnosticsFail)
{
    MissionConfig config{100.0, 1000.0, false, true, true, true};

    EXPECT_FALSE(prepareForFlight(config));
}

// Priority: P0 - proves a real power failure actually blocks the mission
// Entry: a real MissionConfig with powerOk = false, every other check true
// Exit: prepareForFlight returns false
TEST(PrepareForFlightIntegration, ReturnsFalseWhenPowerIsOffline)
{
    MissionConfig config{100.0, 1000.0, true, false, true, true};

    EXPECT_FALSE(prepareForFlight(config));
}

// Priority: P0 - proves a real navigation failure actually blocks the mission
// Entry: a real MissionConfig with navigationOk = false, every other check true
// Exit: prepareForFlight returns false
TEST(PrepareForFlightIntegration, ReturnsFalseWhenNavigationIsNotLocked)
{
    MissionConfig config{100.0, 1000.0, true, true, false, true};

    EXPECT_FALSE(prepareForFlight(config));
}

// Priority: P0 - proves a real communications failure actually blocks the mission
// Entry: a real MissionConfig with communicationsOk = false, every other check true
// Exit: prepareForFlight returns false
TEST(PrepareForFlightIntegration, ReturnsFalseWhenCommunicationsAreDown)
{
    MissionConfig config{100.0, 1000.0, true, true, true, false};

    EXPECT_FALSE(prepareForFlight(config));
}

// Priority: P0 - a missing target altitude must block launch, not release the payload
// Entry: a real MissionConfig with destinationAltitude = 0.0, every check true
// Exit: prepareForFlight returns false
TEST(PrepareForFlightIntegration, ReturnsFalseWhenDestinationIsMissing)
{
    MissionConfig config{100.0, 0.0, true, true, true, true};

    EXPECT_FALSE(prepareForFlight(config));
}

// Priority: P0 - proves the real deployment-check wiring works at all
// Entry: a real MissionConfig with every check set to true
// Exit: readyToDeploy returns true
TEST(ReadyToDeployIntegration, ReturnsTrueWhenEveryRealCheckPasses)
{
    MissionConfig config{100.0, 1000.0, true, true, true, true};

    EXPECT_TRUE(readyToDeploy(config));
}

// Priority: P0 - proves a real power failure actually blocks deployment
// Entry: a real MissionConfig with powerOk = false, every other check true
// Exit: readyToDeploy returns false
TEST(ReadyToDeployIntegration, ReturnsFalseWhenPowerIsOffline)
{
    MissionConfig config{100.0, 1000.0, true, false, true, true};

    EXPECT_FALSE(readyToDeploy(config));
}

// Priority: P0 - proves a real navigation failure actually blocks deployment
// Entry: a real MissionConfig with navigationOk = false, every other check true
// Exit: readyToDeploy returns false
TEST(ReadyToDeployIntegration, ReturnsFalseWhenNavigationIsNotLocked)
{
    MissionConfig config{100.0, 1000.0, true, true, false, true};

    EXPECT_FALSE(readyToDeploy(config));
}

// Priority: P0 - proves a real communications failure actually blocks deployment
// Entry: a real MissionConfig with communicationsOk = false, every other check true
// Exit: readyToDeploy returns false
TEST(ReadyToDeployIntegration, ReturnsFalseWhenCommunicationsAreDown)
{
    MissionConfig config{100.0, 1000.0, true, true, true, false};

    EXPECT_FALSE(readyToDeploy(config));
}

// Priority: P1 - telemetry failing doesn't make the mission unsafe today,
// but it would blind us to what happened, which matters for diagnosis
// Entry: a fresh temporary database file, one real logState(Flying, 42.0) call
// Exit: querying the file directly (not through TelemetryLog) returns exactly
// one row matching state="Flying", altitude=42.0, deployed="false"
TEST(TelemetryLogIntegration, WritesStateToRealDatabase)
{
    const char* dbPath = "test_telemetry.db";
    std::remove(dbPath);

    {
        TelemetryLog telemetry(dbPath);
        telemetry.logState(MissionState::Flying, 42.0);
    }

    sqlite3* db = nullptr;
    sqlite3_open(dbPath, &db);

    sqlite3_stmt* stmt = nullptr;
    sqlite3_prepare_v2(db, "SELECT state, altitude, deployed FROM telemetry;", -1, &stmt, nullptr);

    ASSERT_EQ(sqlite3_step(stmt), SQLITE_ROW);
    std::string state = reinterpret_cast<const char*>(sqlite3_column_text(stmt, 0));
    double altitude = sqlite3_column_double(stmt, 1);
    std::string deployed = reinterpret_cast<const char*>(sqlite3_column_text(stmt, 2));

    EXPECT_EQ(state, "Flying");
    EXPECT_DOUBLE_EQ(altitude, 42.0);
    EXPECT_EQ(deployed, "false");

    sqlite3_finalize(stmt);
    sqlite3_close(db);
    std::remove(dbPath);
}

// Priority: P1 - regression test for a real silent-failure bug: TelemetryLog
// used to ignore sqlite3_open's and sqlite3_step's return codes entirely, so
// a database that couldn't be opened failed with zero indication anything
// had gone wrong
// Entry: a dbPath pointing at a directory that does not exist
// Exit: both construction and logState() complete without crashing - the
// program degrades gracefully (and now prints why) instead of silently
// losing telemetry
TEST(TelemetryLogIntegration, HandlesUnopenableDatabaseWithoutCrashing)
{
    TelemetryLog telemetry("/this/directory/does/not/exist/telemetry.db");
    telemetry.logState(MissionState::Flying, 42.0);

    SUCCEED();
}

// ===========================================================================
// Regression tests
// Lock in a known-good result so a future change can't silently alter it.
// ===========================================================================

// Priority: P1 - guards against silent drift in the parser or the committed
// file; not an active safety hazard by itself
// Entry: the real, committed mission.cfg
// Exit: parsed values exactly match fuelLevel=100.0, destinationAltitude=1000.0,
// diagnosticsOk/powerOk/navigationOk/communicationsOk all true
TEST(LoadConfigRegression, MatchesCommittedMissionConfig)
{
    MissionConfig config = loadConfig("mission.cfg");

    EXPECT_DOUBLE_EQ(config.fuelLevel, 100.0);
    EXPECT_DOUBLE_EQ(config.destinationAltitude, 1000.0);
    EXPECT_TRUE(config.diagnosticsOk);
    EXPECT_TRUE(config.powerOk);
    EXPECT_TRUE(config.navigationOk);
    EXPECT_TRUE(config.communicationsOk);
}

// Priority: P0 - this is the regression test for a real crash bug: loadConfig
// used to call the throwing std::stod with no handling, so a malformed
// number in mission.cfg would crash the whole program
// Entry: a scratch config file where fuelLevel's value is not a valid number,
// every other field valid
// Exit: fuelLevel stays at its fail-safe default (0.0); every other field
// still parses correctly (the malformed line doesn't take down the rest)
TEST(LoadConfigRegression, FallsBackToDefaultOnMalformedNumber)
{
    const char* path = "test_malformed_number.cfg";
    std::ofstream cfg(path);
    cfg << "fuelLevel=not_a_number\n"
        << "destinationAltitude=1000.0\n"
        << "diagnosticsOk=true\n"
        << "powerOk=true\n"
        << "navigationOk=true\n"
        << "communicationsOk=true\n";
    cfg.close();

    MissionConfig config = loadConfig(path);

    EXPECT_DOUBLE_EQ(config.fuelLevel, 0.0);
    EXPECT_DOUBLE_EQ(config.destinationAltitude, 1000.0);
    EXPECT_TRUE(config.diagnosticsOk);
    EXPECT_TRUE(config.powerOk);
    EXPECT_TRUE(config.navigationOk);
    EXPECT_TRUE(config.communicationsOk);

    std::remove(path);
}

// Priority: P0 - this is the regression test for a real data-loss bug: an
// overlong line used to set failbit and silently stop parsing every line
// after it, with no error printed
// Entry: a scratch config file whose first line is over 128 characters,
// followed by every other field with a valid value
// Exit: the overlong field stays at its fail-safe default, but every field
// after it still parses correctly (parsing continues past the bad line)
TEST(LoadConfigRegression, ContinuesParsingAfterOverlongLine)
{
    const char* path = "test_overlong_line.cfg";
    std::ofstream cfg(path);
    cfg << "fuelLevel=" << std::string(200, 'x') << "\n"
        << "destinationAltitude=1000.0\n"
        << "diagnosticsOk=true\n"
        << "powerOk=true\n"
        << "navigationOk=true\n"
        << "communicationsOk=true\n";
    cfg.close();

    MissionConfig config = loadConfig(path);

    EXPECT_DOUBLE_EQ(config.fuelLevel, 0.0);
    EXPECT_DOUBLE_EQ(config.destinationAltitude, 1000.0);
    EXPECT_TRUE(config.diagnosticsOk);
    EXPECT_TRUE(config.powerOk);
    EXPECT_TRUE(config.navigationOk);
    EXPECT_TRUE(config.communicationsOk);

    std::remove(path);
}

// Priority: P0 - regression test: "nan" used to be accepted and the climb
// never ended; "inf" and trailing junk were accepted too
// Entry: scratch config files whose destinationAltitude is nan, inf, or 100abc
// Exit: destinationAltitude stays at its fail-safe default (0.0) each time
TEST(LoadConfigRegression, RejectsNonFiniteAndPartialNumbers)
{
    const char* path = "test_bad_number.cfg";
    for (const char* value : {"nan", "inf", "100abc"})
    {
        std::ofstream cfg(path);
        cfg << "destinationAltitude=" << value << "\n";
        cfg.close();

        EXPECT_DOUBLE_EQ(loadConfig(path).destinationAltitude, 0.0) << value;
    }
    std::remove(path);
}

// ===========================================================================
// End-to-end tests
// Run the real, compiled program as a whole and check what it actually
// produced. No piece is isolated or faked - this is the full system.
// ===========================================================================

// Priority: P0 - the single strongest build-acceptance check available;
// exercises the real binary, real config file, and real database together
// Entry: the real, committed mission.cfg (every check true), a fresh telemetry.db
// Exit: the craft process exits 0, and telemetry.db's last row is
// state="PayloadReleased", deployed="true"
TEST(CraftEndToEnd, ProducesSuccessfulTelemetryRun)
{
    std::remove("telemetry.db");

    int result = std::system("./build/craft > /dev/null");
    ASSERT_EQ(WEXITSTATUS(result), 0);

    sqlite3* db = nullptr;
    sqlite3_open("telemetry.db", &db);

    sqlite3_stmt* stmt = nullptr;
    sqlite3_prepare_v2(db, "SELECT state, deployed FROM telemetry ORDER BY id DESC LIMIT 1;", -1, &stmt, nullptr);

    ASSERT_EQ(sqlite3_step(stmt), SQLITE_ROW);
    std::string finalState = reinterpret_cast<const char*>(sqlite3_column_text(stmt, 0));
    std::string deployed = reinterpret_cast<const char*>(sqlite3_column_text(stmt, 1));

    EXPECT_EQ(finalState, "PayloadReleased");
    EXPECT_EQ(deployed, "true");

    sqlite3_finalize(stmt);
    sqlite3_close(db);
}

// Priority: P0 - the mirror image of the test above; proves the real system
// correctly aborts instead of just correctly succeeding
// Entry: an isolated scratch mission.cfg with powerOk=false, a fresh scratch
// telemetry.db (the real project-root files are never touched)
// Exit: the craft process exits 1, and telemetry.db's last row is
// state="Failed", deployed="false"
TEST(CraftEndToEnd, AbortsAndLogsFailedWhenPrepCheckFails)
{
    std::filesystem::path scratchDir = "test_scratch_fail";
    std::filesystem::remove_all(scratchDir);
    std::filesystem::create_directory(scratchDir);

    std::ofstream cfg(scratchDir / "mission.cfg");
    cfg << "fuelLevel=100.0\n"
        << "destinationAltitude=1000.0\n"
        << "diagnosticsOk=true\n"
        << "powerOk=false\n"
        << "navigationOk=true\n"
        << "communicationsOk=true\n";
    cfg.close();

    std::string runCommand = "cd " + scratchDir.string() + " && ../build/craft > /dev/null";
    int result = std::system(runCommand.c_str());

    sqlite3* db = nullptr;
    sqlite3_open((scratchDir / "telemetry.db").c_str(), &db);

    sqlite3_stmt* stmt = nullptr;
    sqlite3_prepare_v2(db, "SELECT state, deployed FROM telemetry ORDER BY id DESC LIMIT 1;", -1, &stmt, nullptr);

    ASSERT_EQ(sqlite3_step(stmt), SQLITE_ROW);
    std::string finalState = reinterpret_cast<const char*>(sqlite3_column_text(stmt, 0));
    std::string deployed = reinterpret_cast<const char*>(sqlite3_column_text(stmt, 1));

    EXPECT_EQ(WEXITSTATUS(result), 1);
    EXPECT_EQ(finalState, "Failed");
    EXPECT_EQ(deployed, "false");

    sqlite3_finalize(stmt);
    sqlite3_close(db);

    std::filesystem::remove_all(scratchDir);
}

// Priority: P0 - a failure in flight must abort, never continue to deployment
// Entry: current state is Flying, flightHealthy = false, even at the destination
// Exit: next state is Failed
TEST(Step, FlyingAbortsWhenASystemFails)
{
    EXPECT_EQ(step(MissionState::Flying, true, 500, 1000, false, false), MissionState::Failed);
    EXPECT_EQ(step(MissionState::Flying, true, 1000, 1000, true, false), MissionState::Failed);
}

// Priority: P0 - the fault must start exactly at its altitude
// Entry: power set to fail at 500; check 499 and 500
// Exit: no fault below, "power" at the limit
TEST(InFlightFault, StartsAtTheConfiguredAltitude)
{
    MissionConfig config{100.0, 1000.0, true, true, true, true};
    config.powerFailAltitude = 500.0;

    EXPECT_EQ(inFlightFault(config, 499.0), nullptr);
    EXPECT_STREQ(inFlightFault(config, 500.0), "power");
}

// Priority: P1 - each system must be reported by name
// Entry: navigation, then communications, set to fail from altitude 0
// Exit: the matching name is returned
TEST(InFlightFault, NamesTheFailedSystem)
{
    MissionConfig config{100.0, 1000.0, true, true, true, true};
    config.communicationsFailAltitude = 0.0;
    EXPECT_STREQ(inFlightFault(config, 0.0), "communications");

    config.navigationFailAltitude = 0.0;
    EXPECT_STREQ(inFlightFault(config, 0.0), "navigation");
}

// Priority: P0 - diagnostics had no unit test of its own
// Entry: checkDiagnostics with true, then false
// Exit: returns the same value
TEST(CheckDiagnostics, ReportsTheDiagnosticsFlag)
{
    EXPECT_TRUE(checkDiagnostics(true));
    EXPECT_FALSE(checkDiagnostics(false));
}
