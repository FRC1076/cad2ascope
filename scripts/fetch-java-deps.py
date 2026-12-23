# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Download the WPILib, AdvantageKit and JUnit jars the generated-Java tests need, into a Maven-layout folder.

    python scripts/fetch-java-deps.py <folder>                  then   WPILIB_MAVEN=<folder> uv run pytest
    python scripts/fetch-java-deps.py <folder> --wpilib 2027    then   WPILIB_MAVEN_2027=<folder> uv run pytest
                                                                      (with JAVA_HOME_2027 set to a JDK 25)

Used by CI, where the WPILib installer is not available. The 2026 versions match the WPILib 2026.2.1 installer's
offline Maven repository. 2027 is pinned to one beta, because names may still change before the 2027 release; its
jars are built for Java 25. Each jar is checked against the .sha1 file its repository publishes.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import requests  # carries its own CA bundle; urllib in uv's macOS Python has none

WPILIB = "https://frcmaven.wpi.edu/artifactory/release"
CENTRAL = "https://repo1.maven.org/maven2"
AKIT = "https://frcmaven.wpi.edu/artifactory/littletonrobotics-mvn-release"  # from AdvantageKit's vendordep
WPI_VERSION = "2026.2.1"
WPI_2027 = "2027.1-1.0-beta"  # WPILib 2027 moved to the org.wpilib group and packages


def ejml(version: str) -> list[tuple[str, str, str, str]]:
    return [(CENTRAL, "org.ejml", name, version) for name in ("ejml-core", "ejml-ddense", "ejml-simple")]


COMMON = [
    (CENTRAL, "com.fasterxml.jackson.core", "jackson-annotations", "2.19.2"),
    (CENTRAL, "com.fasterxml.jackson.core", "jackson-core", "2.19.2"),
    (CENTRAL, "com.fasterxml.jackson.core", "jackson-databind", "2.19.2"),
    (CENTRAL, "us.hebi.quickbuf", "quickbuf-runtime", "1.4"),
    (CENTRAL, "org.junit.jupiter", "junit-jupiter-api", "5.10.1"),
    (CENTRAL, "org.junit.jupiter", "junit-jupiter-engine", "5.10.1"),
    (CENTRAL, "org.junit.platform", "junit-platform-commons", "1.10.1"),
    (CENTRAL, "org.junit.platform", "junit-platform-engine", "1.10.1"),
    (CENTRAL, "org.junit.platform", "junit-platform-launcher", "1.10.1"),
    (CENTRAL, "org.opentest4j", "opentest4j", "1.3.0"),
    (CENTRAL, "org.apiguardian", "apiguardian-api", "1.1.2"),
]
JARS_2027 = [
    *(
        (WPILIB, f"org.wpilib.{group}", f"{artifact}-java", WPI_2027)
        for group, artifact in [
            ("wpimath", "wpimath"),
            ("wpiunits", "wpiunits"),
            ("wpiutil", "wpiutil"),
            ("wpilibj", "wpilibj"),
            ("commandsv2", "commandsv2"),
            ("tunables", "tunables"),
            ("hal", "hal"),
            ("ntcore", "ntcore"),
            ("datalog", "datalog"),
            ("telemetry", "telemetry"),
        ]
    ),
    # Built before the beta: the visualizer compiles with it, but a robot program should crash (readiness-checks.md
    # section 5). Move this to AdvantageKit's first version for the beta when there is one (HUMAN-CHECKLIST item 18).
    (AKIT, "org.littletonrobotics.akit", "akit-java", "27.0.0-alpha-7"),
    *ejml("0.46.0"),  # gradle/libs.versions.toml at allwpilib tag v2027.1-1.0-beta
    *COMMON,
]
JARS = [
    (WPILIB, "edu.wpi.first.wpimath", "wpimath-java", WPI_VERSION),
    (WPILIB, "edu.wpi.first.wpiunits", "wpiunits-java", WPI_VERSION),
    (WPILIB, "edu.wpi.first.wpiutil", "wpiutil-java", WPI_VERSION),
    (WPILIB, "edu.wpi.first.wpilibj", "wpilibj-java", WPI_VERSION),
    (WPILIB, "edu.wpi.first.wpilibNewCommands", "wpilibNewCommands-java", WPI_VERSION),
    (WPILIB, "edu.wpi.first.hal", "hal-java", WPI_VERSION),
    (WPILIB, "edu.wpi.first.ntcore", "ntcore-java", WPI_VERSION),
    (AKIT, "org.littletonrobotics.akit", "akit-java", "26.0.2"),  # FRC 1076's 2026 robot code uses this
    *ejml("0.44.0"),
    *COMMON,
]


def fetch(url: str) -> bytes:
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return r.content


def main(dest: Path, jars: list[tuple[str, str, str, str]] = JARS) -> int:
    for repo, group, artifact, version in jars:
        rel = Path(*group.split("."), artifact, version, f"{artifact}-{version}.jar")
        out = dest / rel
        if out.is_file():
            continue
        url = f"{repo}/{rel.as_posix()}"
        data = fetch(url)
        expected = fetch(url + ".sha1").decode().split()[0].strip()
        actual = hashlib.sha1(data).hexdigest()  # noqa: S324 (Maven's published checksum format)
        if actual != expected:
            print(f"checksum mismatch for {url}", file=sys.stderr)
            return 1
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        print(f"fetched {rel.as_posix()}")
    return 0


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Download the jars the generated-Java tests need.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--wpilib", type=int, choices=[2026, 2027], default=2026)
    args = parser.parse_args()
    raise SystemExit(main(args.folder, JARS_2027 if args.wpilib == 2027 else JARS))
