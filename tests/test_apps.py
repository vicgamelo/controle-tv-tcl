import subprocess
import unittest

from controle_tv.adb import Adb, parse_activities
from controle_tv.apps import KNOWN, AppError, Apps, describe, initials, pretty_name

from .test_remote import MemState

YOUTUBE = "com.google.android.youtube.tv"
PRIME = "com.amazon.amazonvideo.livingroom"
NETFLIX = "com.netflix.ninja"

# saída real de uma TCL Android 9
QUERY_OUTPUT = """6 activities found:
  Activity #0:
    priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true
    com.android.vending/com.google.android.finsky.tvmainactivity.TvMainActivity
  Activity #1:
    priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true
    com.google.android.youtube.tv/com.google.android.apps.youtube.tv.activity.ShellActivity
  Activity #2:
    priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true
    com.tcl.tv/.TVActivity
  Activity #3:
    priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=false
    com.amazon.amazonvideo.livingroom/com.amazon.ignition.IgnitionActivity
"""


class FakeRemote:
    def __init__(self, opens=()):
        self.opens = set(opens)   # pacotes que "estão instalados"
        self.links = []
        self.error = None
        self.connected = True

    def open_link(self, link):
        if not self.connected:
            return False
        self.links.append(link)
        return True

    def wait_app(self, package, timeout=6):
        return package in self.opens


class FakeAdb:
    def __init__(self, apps=None, online=True, launches=True):
        self.apps, self.online, self.launches = apps, online, launches
        self.launched = []

    def connect(self):
        return self.online

    def launcher_apps(self):
        return self.apps

    def launch(self, package, activity):
        self.launched.append((package, activity))
        return self.launches


class NamesTest(unittest.TestCase):
    def test_pretty_name_skips_generic_segments(self):
        self.assertEqual(pretty_name("com.acme.superplayer"), "Superplayer")
        self.assertEqual(pretty_name("br.com.acme.tv"), "Acme")
        self.assertEqual(pretty_name("com.njtv"), "Njtv")
        self.assertEqual(pretty_name("tv.app"), "tv.app")

    def test_initials(self):
        self.assertEqual([initials(n) for n in ("YouTube", "Prime Video", "Disney+", "TV ao vivo")],
                         ["Y", "PV", "D+", "TA"])

    def test_describe_known_and_unknown(self):
        self.assertEqual(describe(YOUTUBE)["name"], "YouTube")
        unknown = describe("com.acme.superplayer")
        self.assertEqual((unknown["id"], unknown["name"], unknown["initials"]), ("com.acme.superplayer", "Superplayer", "S"))
        self.assertTrue(unknown["color"].startswith("hsl("))
        self.assertEqual(unknown["color"], describe("com.acme.superplayer")["color"])

    def test_catalog_links_are_https(self):
        for package, (name, color, link) in KNOWN.items():
            self.assertTrue(name and color.startswith("#"), package)
            self.assertTrue(link is None or link.startswith("https://"), package)


class AdbTest(unittest.TestCase):
    def test_parse_real_output(self):
        self.assertEqual(parse_activities(QUERY_OUTPUT), [
            ("com.android.vending", "com.google.android.finsky.tvmainactivity.TvMainActivity"),
            (YOUTUBE, "com.google.android.apps.youtube.tv.activity.ShellActivity"),
            ("com.tcl.tv", ".TVActivity"),
            (PRIME, "com.amazon.ignition.IgnitionActivity"),
        ])
        self.assertEqual(parse_activities("No activities found\n"), [])
        self.assertEqual(parse_activities(None), [])

    def make(self, outputs):
        calls = []

        def run(cmd, **kwargs):
            calls.append(cmd)
            result = outputs(cmd)
            if isinstance(result, Exception):
                raise result
            return subprocess.CompletedProcess(cmd, 0 if result is not None else 1, stdout=result or "")

        adb = Adb("10.0.0.5", binary="/usr/bin/adb", run=run)
        adb.port_open = lambda: True
        return adb, calls

    def test_connect_requires_authorized_device(self):
        adb, _ = self.make(lambda cmd: "device\n" if "get-state" in cmd else "connected")
        self.assertTrue(adb.connect())
        adb, _ = self.make(lambda cmd: None if "get-state" in cmd else "connected")  # unauthorized
        self.assertFalse(adb.connect())

    def test_without_binary_or_port_nothing_runs(self):
        adb, calls = self.make(lambda cmd: "device")
        adb.binary = None
        self.assertFalse(adb.connect())
        adb.binary, adb.port_open = "/usr/bin/adb", lambda: False
        self.assertFalse(adb.connect())
        self.assertEqual(calls, [])

    def test_launch_starts_the_activity(self):
        adb, calls = self.make(lambda cmd: "Starting: Intent { cmp=com.tcl.tv/.TVActivity }")
        self.assertTrue(adb.launch("com.tcl.tv", ".TVActivity"))
        self.assertEqual(calls[-1][1:], ["-s", "10.0.0.5:5555", "shell", "am", "start", "-n", "com.tcl.tv/.TVActivity"])

    def test_launch_reports_android_error(self):
        adb, _ = self.make(lambda cmd: "Error type 3\nError: Activity class does not exist.")
        self.assertFalse(adb.launch("com.tcl.tv", ".Nope"))

    def test_launch_rejects_shell_injection(self):
        adb, calls = self.make(lambda cmd: "ok")
        self.assertFalse(adb.launch("com.tcl.tv; reboot", ".TVActivity"))
        self.assertFalse(adb.launch("com.tcl.tv", ".A$(reboot)"))
        self.assertEqual(calls, [])

    def test_launch_reconnects_once_when_tv_dropped_adb(self):
        state = {"dropped": True}

        def outputs(cmd):
            if "connect" in cmd:
                state["dropped"] = False
                return "connected"
            if "get-state" in cmd:
                return "device"
            return None if state["dropped"] else "Starting: Intent"

        adb, calls = self.make(outputs)
        self.assertTrue(adb.launch("com.tcl.tv", ".TVActivity"))
        self.assertEqual(sum("am" in c for c in calls), 2)

    def test_timeout_is_a_failure_not_a_crash(self):
        adb, _ = self.make(lambda cmd: subprocess.TimeoutExpired(cmd, 8))
        self.assertIsNone(adb.launcher_apps())


class AppsTest(unittest.TestCase):
    def test_with_adb_lists_what_is_installed(self):
        state = MemState()
        apps = Apps(FakeRemote(), state, FakeAdb([(PRIME, "a.B"), ("com.njtv", "x.Main"), (YOUTUBE, "y.Shell")]))
        self.assertTrue(apps.refresh())
        self.assertEqual([a["name"] for a in apps.entries()], ["Njtv", "Prime Video", "YouTube"])
        self.assertEqual(state.get("apps"), [[PRIME, "a.B"], ["com.njtv", "x.Main"], [YOUTUBE, "y.Shell"]])

    def test_refresh_fails_without_adb_and_keeps_last_list(self):
        state = MemState(apps=[[YOUTUBE, "y.Shell"]])
        for adb in (None, FakeAdb(online=False), FakeAdb(apps=None)):
            apps = Apps(FakeRemote(), state, adb)
            self.assertFalse(apps.refresh())
            self.assertEqual([a["id"] for a in apps.entries()], [YOUTUBE])

    def test_launch_through_adb(self):
        adb = FakeAdb()
        remote = FakeRemote()
        Apps(remote, MemState(apps=[["com.njtv", "x.Main"]]), adb).launch("com.njtv")
        self.assertEqual(adb.launched, [("com.njtv", "x.Main")])
        self.assertEqual(remote.links, [])

    def test_adb_failure_falls_back_to_link_when_there_is_one(self):
        remote = FakeRemote(opens=[YOUTUBE])
        state = MemState(apps=[[YOUTUBE, "y.Shell"], ["com.njtv", "x.Main"]])
        apps = Apps(remote, state, FakeAdb(launches=False))
        apps.launch(YOUTUBE)
        self.assertEqual(remote.links, ["https://www.youtube.com"])
        with self.assertRaises(AppError):
            apps.launch("com.njtv")  # sem link conhecido não há outro caminho

    def test_app_outside_installed_list_is_refused(self):
        apps = Apps(FakeRemote(opens=[NETFLIX]), MemState(apps=[[YOUTUBE, "y.Shell"]]), FakeAdb())
        with self.assertRaises(AppError):
            apps.launch(NETFLIX)
        with self.assertRaises(AppError):
            apps.launch("qualquer.coisa")

    def test_without_adb_uses_known_links_and_hides_what_does_not_open(self):
        state = MemState()
        remote = FakeRemote(opens=[YOUTUBE, PRIME])
        apps = Apps(remote, state)
        self.assertEqual({a["id"] for a in apps.entries()}, {p for p, v in KNOWN.items() if v[2]})
        apps.launch(YOUTUBE)
        with self.assertRaises(AppError) as error:
            apps.launch(NETFLIX)
        self.assertIn("Netflix", str(error.exception))
        self.assertNotIn(NETFLIX, {a["id"] for a in apps.entries()})
        self.assertIn(YOUTUBE, {a["id"] for a in apps.entries()})
        with self.assertRaises(AppError):
            apps.launch("com.android.vending")  # conhecido, mas sem link: não dá sem ADB

    def test_disconnected_tv_does_not_hide_the_app(self):
        state = MemState()
        remote = FakeRemote()
        remote.connected, remote.error = False, "TV inacessível"
        apps = Apps(remote, state)
        with self.assertRaises(AppError) as error:
            apps.launch(YOUTUBE)
        self.assertEqual(str(error.exception), "TV inacessível")
        self.assertIn(YOUTUBE, {a["id"] for a in apps.entries()})


if __name__ == "__main__":
    unittest.main()
