# The drive crash on Windows

> **Historical record.** First written on 2027-01-01, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: fixed 2027-01-01 on the `drive-windows` branch, waiting for review.

## What happened

On one Windows computer, `cad2ascope drive` 0.10.5 printed its notes and ended. There was no window and no error. The exit code was -1073741819, which is Windows' number for a program that used memory it may not use (an access violation).

## What we found

We ran the real command on GitHub's Windows computers.

- **On a normal one, it works.** pygame-ce 2.5.8 and 2.5.9 both work.
- **With an old `msvcp140.dll`, it crashes every time,** with the same exit code. That file is part of Microsoft's C++ runtime, which many programs share. The crash is in `import ntcore`, the package that sends poses to AdvantageScope.

| `msvcp140.dll` in Windows' System32 folder | 0.10.5 | With the fix |
| --- | --- | --- |
| 14.52 and 14.40 | works | works (tested with 14.52) |
| 14.34 | crashes (4 of 4) | works (4 of 4) |
| 14.29 | crashes (4 of 4) | works (4 of 4) |
| none | ends with a Python error (4 of 4) | works (4 of 4) |

ntcore comes with a new copy, in the `msvc-runtime` package. But Windows doesn't look for it in a virtual environment, which is what `uvx` makes. It loads the copy in System32.

The computer where it first crashed has 14.29, and its crash report names the same place in ntcore as ours. So this is very likely the cause there too. The fix hasn't been tried on that computer yet. This PowerShell command shows a computer's version:
```
(Get-Item C:\Windows\System32\msvcp140.dll).VersionInfo.FileVersion
```

## What changed

- `drive_nt.py` loads the new copy before it imports ntcore. Windows then uses that one.
- `drive` turns on Python's crash report, so a crash inside a package prints what was running.
- `.github/workflows/drive-windows.yml` runs the real drive on Windows with the newest packages, and again with an old `msvcp140.dll`. The tests couldn't catch this: they use the versions in `uv.lock`, a stand-in for the screen, and a computer with a new `msvcp140.dll`.
- We didn't pin pygame-ce, because nothing showed that it was at fault.

## Limits

GitHub's computers have no gamepad and no graphics card, so problems with those can't show up there.
