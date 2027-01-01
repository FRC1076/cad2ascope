// Runs RobotVisualizer and SweepRobotModel in the real Commands v3 scheduler, on a disabled robot.
import first.robot.generated.RobotModel.Signal;
import first.robot.visualization.RobotVisualizer;
import first.robot.visualization.SweepRobotModel;
import org.wpilib.command3.Command;
import org.wpilib.command3.DisabledRobot;
import org.wpilib.command3.Scheduler;
import org.wpilib.system.RobotController;

public class RunSweepV3 {
  public static void main(String[] args) {
    RobotController.setTimeSource(System::nanoTime);
    DisabledRobot.use();
    Scheduler scheduler = Scheduler.getDefault();
    RobotVisualizer visualizer = new RobotVisualizer();
    visualizer.set(Signal.values()[0], 0.125);
    visualizer.setSetpoint(Signal.values()[0], 0.25);
    Command sweep = SweepRobotModel.sweep(visualizer, 0.2);

    loop(scheduler, "measured", 2);
    for (int i = 1; i <= 2; i++) { // the same command can run again
      scheduler.schedule(sweep);
      int loops = 0;
      do {
        loop(scheduler, "sweep" + i, 1);
        loops++;
      } while (scheduler.isScheduledOrRunning(sweep) && loops < 1000);
    }
    loop(scheduler, "measured", 2);

    scheduler.schedule(sweep);
    loop(scheduler, "sweep3", 3);
    scheduler.cancel(sweep);
    loop(scheduler, "canceled", 2);
  }

  private static void loop(Scheduler scheduler, String label, int times) {
    for (int i = 0; i < times; i++) {
      System.out.println("# " + label);
      scheduler.run();
    }
  }
}
