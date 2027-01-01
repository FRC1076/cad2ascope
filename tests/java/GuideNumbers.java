// Runs WPILib 2027's simulation classes with the inputs on each line of standard input, for
// tests/test_simulation_guide.py. setInput is used and not setInputVoltage, which needs WPILib's native libraries.
import java.util.Scanner;
import org.wpilib.math.system.DCMotor;
import org.wpilib.simulation.ElevatorSim;
import org.wpilib.simulation.LinearSystemSim;
import org.wpilib.simulation.SingleJointedArmSim;

public class GuideNumbers {
  /** Each line: arm or elevator, gearing, inertia or mass, armLength or drumRadius, gravity, start, volts. */
  public static void main(String[] args) {
    DCMotor motor = DCMotor.getKrakenX60(1);
    System.out.println(motor.Kt + " " + motor.R);
    Scanner in = new Scanner(System.in);
    while (in.hasNextLine()) {
      String[] f = in.nextLine().split(" ");
      double gearing = Double.parseDouble(f[1]);
      double weight = Double.parseDouble(f[2]);
      double length = Double.parseDouble(f[3]);
      boolean gravity = Boolean.parseBoolean(f[4]);
      double start = Double.parseDouble(f[5]);
      double volts = Double.parseDouble(f[6]);
      LinearSystemSim<?, ?, ?> sim =
          f[0].equals("arm")
              ? new SingleJointedArmSim(motor, gearing, weight, length, -4, 4, gravity, start)
              : new ElevatorSim(motor, gearing, weight, length, -4, 4, gravity, start);
      sim.setInput(volts);
      sim.update(1e-6);
      double acceleration = sim.getOutput(1) / 1e-6;
      double amps =
          sim instanceof SingleJointedArmSim arm ? arm.getMotorCurrent() : ((ElevatorSim) sim).getMotorCurrent();
      for (int i = 0; i < 50; i++) {
        sim.update(0.02);
      }
      System.out.println(acceleration + " " + amps + " " + (sim.getOutput(0) - start));
    }
  }
}
