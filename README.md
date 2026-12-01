# Qemu-system-ppc ANS GUI

A launcher for the Apple Network Server 700/200 in `qemu-system-ppc`
(`-M ans700`): one 200 MHz PowerPC 604e, the Network Server ROM, and AIX
4.1.5 (ROM 1.1.22) or Mac OS (ROM 2.0, with an ATI Rage 128 Pro). Its main window carries a copy of the
machine's front panel: the four-line, twenty-character LCD, live, with the
keyswitch and the reset button beside it. It also starts the same board as
a Power Macintosh 9500 (`-M pm9500`), for System 7.5.3 and the Mac OS 8
"Copland" developer release D11E4.

The program must sit in the same folder as `qemu-system-ppc` (and
`qemu-img`). Machines are kept in a `Machines` folder next to it, one
subfolder per machine with its `machine.json`, its `nvram.bin`, a generated
`run.command` (`run.bat` on Windows) and the last run's log. The launchers
are written from `machine.json` and should not be edited by hand.

## Which emulator

The `ans700` machine comes from the `ANS-rom` branch of
https://github.com/cat7/ANS-rom. Build `qemu-system-ppc` from that branch
and put this launcher next to it. Upstream QEMU has no Network Server.

## The front panel

The real machine shows POST progress, Open Firmware messages and AIX's
three-digit start-up codes on its LCD. QEMU writes each line that changes
to the machine's `lcd=` character device as `lcdN: <20 characters>`; the
generated command line makes that a local socket server
(`-chardev socket,id=lcd,host=127.0.0.1,port=…,server=on,wait=off`), and
the window connects to it, reconnecting whenever the connection drops.
When a reader connects, QEMU sends all four lines, so the panel shows the
current text however late it connects: also for a machine started in
Terminal or before the program was opened. The LCD is dark while the
machine is off.

Beside it:

- the state (Off, Running, Paused, …), asked over QEMU's control connection
  (QMP, `-qmp tcp:127.0.0.1:…`);
- the keyswitch: Service, Unlocked (QEMU's `normal`) and Locked. Turning it
  while the machine runs turns the key in the machine
  (`qom-set /machine keyswitch`); either way the machine keeps the new
  position for its next start. A key turned by other means shows here too;
- Reset, the front reset button (`system_reset`).

Under the LCD, for Windows NT:

- Ctrl+Alt+Del, sent to the machine's keyboard (`send-key`), for NT's logon
  on a Mac keyboard without a forward-delete key.
- Configure firmware, Install from CD, Start NT: type the commands that run
  the NT boot floppy's `setup.of`, `boot.of` and `bootdisk.of` at the
  Open Firmware prompt, through the keyboard, pausing after each line.

Each machine has its own pair of local ports (QMP from 47000, LCD from
48000, the next free one if taken), so the command shown is the one that
runs.

## What it sets up

- ROM (`-bios`): the Network Server ROM, a 4 MB image, chosen by the
  person; a new machine has none. 1.1.22 runs AIX; 2.0 runs Mac OS.
- Memory (`-m`): 16 to 512 MB in pairs of DIMMs (16, 32, 48, 64, 96, 128,
  192, 256, 384, 512 MB, and any other size that splits into up to four
  pairs of DIMMs of at most 64 MB).
- Keyswitch at power-on (`keyswitch=`), power supplies (1 or 2,
  `power-supplies=`).
- Floppy (`-global swim3.drive=`): an image in the internal floppy drive,
  such as the Windows NT boot floppy.
- Clock: counted from 1970 for AIX (the default) or from 1904 for Mac OS
  and Windows NT (`rtc-epoch=mac`). The wrong one shows a date decades off.
- NVRAM (`nvram=`): each machine's own 8 KB `nvram.bin`, blank when the
  machine is first saved; "Reset NVRAM" clears it. With a blank NVRAM Open
  Firmware's console is the screen and the ADB keyboard; with the key at
  Service it looks for an AIX Install CD (or diagnostics floppy) to start
  from.
- Drives (`scsi-hd` / `scsi-cd`, CDs read-only), IDs 0 to 6 on each of
  the three buses (ID 7 is the controller):
  - internal bus 0, the first 53C825A (`scsi.1`): IDs 0-3 are Open
    Firmware's `disk0`-`disk3`;
  - internal bus 1, the second 53C825A (`scsi.2`): IDs 4-6 are `disk4`-`disk6`;
  - the external 53C94 (`scsi.0`).
  The AIX install that is known to work: Install CD at internal bus 0 ID 0,
  disk at ID 2, key at Service, blank NVRAM. Mac OS 8.5 starts from its CD
  on internal bus 0 or 1 (ROM 2.0, Rage 128 Pro). New blank disks are made with
  `qemu-img`. A new disk "for Windows NT" is raw and comes partitioned: a
  32 MB FAT16 system partition at sector 4096 and, after it, a FAT16
  partition NT installs into (at most 2 GB; the rest of a larger disk stays
  free). NT starts from internal bus 1 ID 0, where the dialog puts it.
- Serial ports A and B (the ESCC): a telnet server on a local port each
  (4555 and 4556 by default; `telnet 127.0.0.1 PORT`), or off. AIX's
  serial console is on port B; Open Firmware's on port A once its console
  is set to `ttya`.
- Video card: the built-in Cirrus 54M30 (AIX), or an ATI Rage 128 Pro in
  PCI slot D of the second bridge in its place (Mac OS; `onboard-video=off`),
  with the card's Mac ROM chosen by the person. The card is given the PCI
  device id from its ROM (`device-id=`), as Open Firmware requires.
- Screen: shown with cocoa or sdl (gtk off a Mac), or `none` for no window at all (the front panel and the serial
  ports still work). Option/Command swap with cocoa.
- Network: the built-in MACE Ethernet (`-nic`) with slirp (port forwards
  from 127.0.0.1; 2323 -> 23 is telnet into AIX), vmnet (macOS) or tap
  (Windows), or none. The Ethernet address is editable per machine.
- Extra QEMU arguments, added at the end.

The main window shows the command line, copies it as one line, starts the
machine (its output shown from `last-run.log`) and stops it. "Start in
Terminal" runs `run.command` in Terminal instead; vmnet and host ports
below 1024 always go that way, since they need `sudo`.

- Start date (`-rtc base=YYYY-MM-DDT12:00:00`): the date the clock starts
  at; empty for today.

## The Power Macintosh 9500

Choose "Power Macintosh 9500" as the machine in the editor. It is the
Network Server board with what a 9500 has instead: no front panel (no LCD,
keyswitch or second power supply), no 53C825As or 54M30, the internal MESH
bus (`scsi.1`), the 53C94 (`scsi.0`), and six free PCI slots. The clock
always counts from 1904. Its settings:

- ROM: the 7200/7500/8500/9500 ROM (4 MB, checksum 9630C68B).
- Video card, in slot A1 (`bandit@f2000000`, `addr=0xd`): the ATI Mach64 GT
  with the card ROM the 9500 shipped with (`ati_mach_gt.rom`), which Copland
  needs; or the Rage 128 Pro, for System 7.5 and Mac OS 8.
- For Copland: a start date in 1996 (later than the install's), and
  "Starts" on the Machine tab, which picks what the Copland disk starts:
  - Copland D11E4: once QEMU answers, the program holds Caps Lock for 25
    seconds (`send-key` with `hold-time`), which the boot command D11E4's
    NVRAM Fixer writes needs to start Copland.
  - System 7.5.3: no Caps Lock. On the Mach64 GT, 7.5.3 hangs while loading
    ATI's "Graphics Accelerator" extension; keep it in "Extensions
    (Disabled)".

  The disk goes on the 53C94 bus, ID 0. Use the NVRAM file the Copland
  install wrote: it holds that boot command.
- The main window shows only the state: there is no Reset for a 9500.

Restart and shut down from the Finder. Stop, and quitting QEMU, are a power
cut: Copland's disk then needs repairs Copland cannot make, and a fresh copy
of the installed disk.

## Requirements

Python 3.11+ with tkinter, standard library only. PyInstaller to build a
bundle.

## Run from source

    python qemu_gui.py

(from a folder holding `qemu-system-ppc`, or put the sources there).

## Build on macOS

With a universal2 python.org framework build of Python:

    /Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13 \
        -m PyInstaller --noconfirm QemuGUI.spec

Result: `dist/Qemu-system-ppc ANS GUI.app`; put it in the folder that
holds `qemu-system-ppc`. For a build that runs only on this machine's
architecture, prefix the command with `QEMUGUI_TARGET_ARCH=arm64` (or
`x86_64`).

## Build on Windows

The same spec, with a Python that has tkinter:

    python -m PyInstaller --noconfirm QemuGUI.spec

Result: the single `dist\Qemu-system-ppc ANS GUI.exe`; put it next to
`qemu-system-ppc.exe`.

## Tests

    python -m unittest discover -s tests      # or: python -m pytest tests

The window tests run when a display is there. `tests/test_live.py` starts
the real emulator headless with the generated command line and reads the
real LCD through the program's own LCD code; it is skipped unless asked
for:

    QEMUGUI_LIVE=1 QEMUGUI_QEMU_DIR=/path/to/qemu QEMUGUI_ROM=/path/to/ans700.rom \
        python -m unittest tests.test_live -v
