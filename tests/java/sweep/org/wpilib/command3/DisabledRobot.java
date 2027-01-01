// Commands v3 asks this class for the robot's state. WPILib's own tests replace it the same way, so the scheduler runs
// without the native libraries. It is in WPILib's package because the method that replaces it is not public.
package org.wpilib.command3;

import org.wpilib.hardware.hal.RobotMode;

public final class DisabledRobot extends RobotStateFetcher {
  public static void use() {
    setFetcher(new DisabledRobot());
  }

  @Override
  long getOpModeId() {
    return 0;
  }

  @Override
  String getOpModeName() {
    return "";
  }

  @Override
  RobotMode getRobotMode() {
    return RobotMode.UNKNOWN;
  }

  @Override
  boolean isEnabled() {
    return false;
  }
}
