#include <gtest/gtest.h>
#include "preparation/fuel.h"

// Deliberately wrong expectation for the dashboard's "Fail demo" button.
// Not part of the default build or the normal CTest suite.
TEST(FailureDemo, EmptyFuelPassesIntentionally)
{
    EXPECT_TRUE(hasFuel(0.0))
        << "Intentional failure demo: an empty tank cannot pass the fuel check.";
}
