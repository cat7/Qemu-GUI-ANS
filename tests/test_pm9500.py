"""The Power Macintosh 9500 (-M pm9500): record, command line, window."""

from __future__ import annotations

import gc
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from qemugui import command, model, paths, qmp  # noqa: E402
from qemugui.model import ScsiDrive, SerialPort  # noqa: E402
from fake_qmp import FakeQMP  # noqa: E402

QD = "/Applications/ANS"
MD = "/Applications/ANS/Machines/Copland"


def copland() -> model.Machine:
    m = model.new_machine("Copland", model.PM9500)
    m.rom = "pm9500.rom"
    m.video_rom = "ati_mach_gt.rom"
    m.start_date = "1996-10-05"
    m.hold_caps_lock = True
    m.display = "cocoa"
    m.serial = [SerialPort("none", 4555), SerialPort("none", 4556)]
    m.network.mode = "none"
    m.scsi = [ScsiDrive("scsi.0", 0, "disk", "/disks/copland.img", "raw"),
              ScsiDrive("scsi.0", 1, "disk", "/disks/apps.img", "raw")]
    return m


class Record(unittest.TestCase):
    def test_new_9500(self):
        m = model.new_machine("x", model.PM9500)
        self.assertEqual((m.machine, m.clock, m.video, m.ram_mb), ("pm9500", "mac", "mach64gt", 64))
        self.assertEqual(model.validate(m, None, check_files=False)[0], [])

    def test_round_trip(self):
        m = copland()
        back = model.Machine.from_json(m.to_json())
        self.assertEqual(back.to_dict(), m.to_dict())
        self.assertEqual(back.machine, "pm9500")
        self.assertTrue(back.hold_caps_lock)

    def test_old_records_are_network_servers(self):
        m = model.Machine.from_dict({"name": "AIX"})
        self.assertEqual((m.machine, m.video, m.start_date), ("ans700", "54m30", ""))

    def test_its_own_buses_and_cards(self):
        m = copland()
        m.scsi.append(ScsiDrive("scsi.2", 0, "disk", "/x.img"))
        m.video = "54m30"
        errors, _w = model.validate(m, None, check_files=False)
        self.assertTrue(any("scsi.2" in e for e in errors))
        self.assertTrue(any("video card" in e for e in errors))

    def test_switching_kind_drops_what_the_board_lacks(self):
        m = model.new_machine("x")
        m.scsi = [ScsiDrive("scsi.1", 0, "disk", "/a.img"), ScsiDrive("scsi.2", 4, "disk", "/b.img")]
        model.set_machine_kind(m, model.PM9500)
        self.assertEqual([s.bus for s in m.scsi], ["scsi.1"])
        self.assertEqual(m.video, "mach64gt")

    def test_dates(self):
        for good in ("", "1996-10-05", "2001-02-28"):
            self.assertTrue(model.date_ok(good), good)
        for bad in ("1996-13-01", "96-10-05", "1960-01-01", "today"):
            self.assertFalse(model.date_ok(bad), bad)
        m = copland()
        m.start_date = "5 Oct 1996"
        self.assertTrue(any("start date" in e for e in model.validate(m, None, check_files=False)[0]))

    def test_card_rom_needed(self):
        m = copland()
        m.video_rom = ""
        self.assertIn("No ROM chosen for the Mach64 GT.", model.start_blockers(m))


class Argv(unittest.TestCase):
    def test_the_copland_line(self):
        argv = command.build_argv(copland(), QD, MD, "darwin", qmp=47001, lcd=48001)
        self.assertEqual(command.group_options(argv), [
            ["-M", f"pm9500,nvram={MD}/nvram.bin"],
            ["-m", "64"],
            ["-bios", f"{QD}/pm9500.rom"],
            ["-rtc", "base=1996-10-05T12:00:00"],
            ["-serial", "null"],
            ["-serial", "null"],
            ["-display", "cocoa"],
            ["-device", f"ati-mach64-gt,bus=bandit@f2000000,addr=0xd,"
                        f"romfile={QD}/ati_mach_gt.rom,device-id=0x4754"],
            ["-nic", "none"],
            ["-drive", "if=none,id=hd-s0id0,file=/disks/copland.img,format=raw"],
            ["-device", "scsi-hd,drive=hd-s0id0,bus=scsi.0,scsi-id=0"],
            ["-drive", "if=none,id=hd-s0id1,file=/disks/apps.img,format=raw"],
            ["-device", "scsi-hd,drive=hd-s0id1,bus=scsi.0,scsi-id=1"],
            ["-qmp", "tcp:127.0.0.1:47001,server=on,wait=off"],
        ])
        self.assertEqual(command.ports_in(argv), (47001, None))

    def test_rage128_goes_in_slot_a1(self):
        m = copland()
        m.video = "rage128pro"
        m.video_rom = "rage.rom"
        dev = command.video_args(m, QD, "darwin")[1]
        self.assertTrue(dev.startswith("ati-rage128-pro,bus=bandit@f2000000,addr=0xd,"))

    def test_start_date_on_the_network_server(self):
        m = model.new_machine("AIX")
        m.start_date = "1999-12-31"
        self.assertIn("base=1999-12-31T12:00:00", command.build_argv(m, QD, MD, "darwin"))


class CapsLock(unittest.TestCase):
    def test_held_through_qmp(self):
        fake = FakeQMP()
        try:
            self.assertTrue(qmp.hold_caps_lock_at_start(fake.port, wait=3))
            sent = [c for c in fake.commands if c["execute"] == "send-key"]
            self.assertEqual(sent[0]["arguments"]["hold-time"], 25000)
            self.assertEqual(fake.keys, [["caps_lock"]])
        finally:
            fake.close()

    def test_gives_up_when_nothing_answers(self):
        self.assertFalse(qmp.hold_caps_lock_at_start(1, wait=0.5))


try:
    import tkinter
    _r = tkinter.Tk()
    _r.destroy()
    TK = True
except Exception:
    TK = False


@unittest.skipUnless(TK, "no display")
class Windows(unittest.TestCase):
    def setUp(self):
        from qemugui import ui_main
        self.ui = ui_main
        self.td = tempfile.TemporaryDirectory()
        self.dir = Path(self.td.name).resolve()
        paths.use_install_dir(self.dir)
        (self.dir / "pm9500.rom").write_bytes(b"\0" * model.ROM_SIZE)
        lib = model.Library()
        m = copland()
        m.rom = "pm9500.rom"
        lib.save(m)
        self.w = ui_main.MainWindow(paths.Settings(), settings_path=self.dir / "settings.json")
        self.w.withdraw()

    def tearDown(self):
        self.w.destroy()
        del self.w
        gc.collect()
        paths.use_install_dir(None)
        self.td.cleanup()

    def test_no_front_panel(self):
        text = self.w.command_line.get("1.0", "end")
        self.assertIn("pm9500,nvram=", text)
        self.assertNotIn("id=lcd", text)
        panel = self.w.panel
        self.assertFalse(panel.view.winfo_ismapped() and panel.view.grid_info())
        self.assertEqual(panel.view.grid_info(), {})
        # no Reset on a 9500: it would cut the power under Copland
        self.assertEqual(panel.reset_button.grid_info(), {})
        self.assertEqual(panel.cget("text"), "Power Macintosh 9500")

    def test_editor_switches_board(self):
        from qemugui import ui_machine
        ed = ui_machine.MachineEditor(self.w, self.w.selected_machine(), self.w.library,
                                      str(self.dir), self.w._on_editor_save)
        self.assertEqual([r.bus for r in ed.drive_rows][::7], ["scsi.0", "scsi.1"])
        m = ed.collect()
        self.assertEqual((m.machine, m.start_date, m.hold_caps_lock), ("pm9500", "1996-10-05", True))
        self.assertEqual([(s.bus, s.id) for s in m.scsi], [("scsi.0", 0), ("scsi.0", 1)])
        ed.kind_var.set(model.MACHINE_LABEL)
        ed._machine_changed()
        self.assertEqual([r.bus for r in ed.drive_rows][::7], ["scsi.1", "scsi.2", "scsi.0"])
        m = ed.collect()
        self.assertEqual((m.machine, m.video, m.hold_caps_lock), ("ans700", "54m30", False))
        self.assertEqual([(s.bus, s.id) for s in m.scsi], [("scsi.0", 0), ("scsi.0", 1)])
        ed.destroy()


if __name__ == "__main__":
    unittest.main()
