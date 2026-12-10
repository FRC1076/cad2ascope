// SPDX-License-Identifier: BSD-3-Clause
// Copyright (c) 2026, The Pioneer Robotics Developers
// Reads a .wpilog with WPILib's own DataLogReader and decodes it with WPILib's own Pose3d.struct, printing one
// tab-separated line per record for tests/test_sweep.py to compare with the Python poses. The imports are filled in
// per WPILib year by java_harness.run_sweep_log_dump (2026: edu.wpi.first.*, 2027: org.wpilib.*).
import __DATALOG__.DataLogReader;
import __DATALOG__.DataLogRecord;
import __GEOMETRY__.Pose3d;
import __STRUCT__.Struct;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.HashMap;
import java.util.Map;

public class SweepLogDump {
  private static String pose(Pose3d p) {
    var q = p.getRotation().getQuaternion();
    return p.getX() + "\t" + p.getY() + "\t" + p.getZ() + "\t" + q.getW() + "\t" + q.getX() + "\t" + q.getY() + "\t"
        + q.getZ();
  }

  private static void schemas(Struct<?> s) {
    System.out.println("wpilib-schema\t" + s.getTypeName() + "\t" + s.getSchema());
    for (Struct<?> child : s.getNested()) {
      schemas(child);
    }
  }

  public static void main(String[] args) throws Exception {
    DataLogReader reader = new DataLogReader(args[0]);
    if (!reader.isValid()) {
      System.out.println("invalid");
      System.exit(1);
    }
    System.out.println("header\t" + reader.getVersion() + "\t" + reader.getExtraHeader());
    schemas(Pose3d.struct);
    Map<Integer, String[]> entries = new HashMap<>();
    for (DataLogRecord record : reader) {
      if (record.isStart()) {
        DataLogRecord.StartRecordData d = record.getStartData();
        entries.put(d.entry, new String[] {d.name, d.type});
        System.out.println("start\t" + d.entry + "\t" + d.name + "\t" + d.type + "\t" + d.metadata);
        continue;
      }
      if (record.isControl()) {
        System.out.println("control");
        continue;
      }
      String[] e = entries.get(record.getEntry());
      String head = e[0] + "\t" + record.getTimestamp();
      ByteBuffer bb = ByteBuffer.wrap(record.getRaw()).order(ByteOrder.LITTLE_ENDIAN);
      switch (e[1]) {
        case "structschema" -> System.out.println("schema\t" + head + "\t" + record.getString());
        case "double" -> System.out.println("double\t" + head + "\t" + record.getDouble());
        case "struct:Pose3d" -> System.out.println("pose\t" + head + "\t" + pose(Pose3d.struct.unpack(bb)));
        case "struct:Pose3d[]" -> {
          int n = record.getSize() / Pose3d.struct.getSize();
          StringBuilder line = new StringBuilder("poses\t" + head + "\t" + n);
          for (int i = 0; i < n; i++) {
            line.append("\t").append(pose(Pose3d.struct.unpack(bb)));
          }
          System.out.println(line);
        }
        default -> System.out.println("other\t" + head);
      }
    }
  }
}
