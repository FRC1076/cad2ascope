// Stand-in for AdvantageKit's Logger that prints each set of poses, so a test can see what RobotVisualizer draws.
package org.littletonrobotics.junction;

import org.wpilib.math.geometry.Pose3d;

public final class Logger {
  private Logger() {}

  public static void recordOutput(String key, Pose3d... value) {
    StringBuilder line = new StringBuilder(key);
    for (Pose3d p : value) {
      var q = p.getRotation().getQuaternion();
      line.append(String.format(java.util.Locale.ROOT, " %.9f %.9f %.9f %.9f %.9f %.9f %.9f",
          p.getX(), p.getY(), p.getZ(), q.getW(), q.getX(), q.getY(), q.getZ()));
    }
    System.out.println(line);
  }
}
