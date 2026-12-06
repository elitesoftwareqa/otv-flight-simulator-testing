#include "mission.h"

MissionState step(MissionState current, bool prepReady, double altitude, double destinationAltitude, bool deploymentReady, bool flightHealthy)
{
    switch (current)
    {
        case MissionState::Idle:
            return MissionState::Preparing;

        case MissionState::Preparing:
            return prepReady ? MissionState::Flying : MissionState::Failed;

        case MissionState::Flying:
            if (!flightHealthy)
            {
                return MissionState::Failed;
            }
            return altitude >= destinationAltitude ? MissionState::DestinationReached : MissionState::Flying;

        case MissionState::DestinationReached:
            return deploymentReady ? MissionState::PayloadReleased : MissionState::Failed;

        case MissionState::PayloadReleased:
            return MissionState::PayloadReleased;

        case MissionState::Failed:
            return MissionState::Failed;
    }

    return MissionState::Failed;
}
