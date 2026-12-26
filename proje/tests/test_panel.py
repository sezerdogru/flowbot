"""Ajan kapatma + panel aç/kapa (video ve görsel) — tarayıcı OLMADAN çalışan hızlı testler.

Kapsam:
  - bot.js birleşimi geçerli JavaScript mi (node --check: çift tanım / sözdizimi hatasını yakalar)
  - SIRA: önce ajan modu kapanır, sonra panel (video: applyVideoPanel, görsel: applyImagePanel; görselde ardından ajan açılır)
  - config -> görev (task) alanları (panel, panel_only, ui) ve panel regex'lerinin kayıttaki düğme metinleriyle eşleşmesi

Gerçek Flow ile olanlar: tests/test_live_sezer.py (FLOW_LIVE=1).
"""
import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import config
from core.server import build_bot
from stages import image_stage, video_stage

PANEL_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "panel", "panel.py")
PANEL_SPEC = importlib.util.spec_from_file_location("flow_panel", PANEL_PATH)
panel = importlib.util.module_from_spec(PANEL_SPEC)
PANEL_SPEC.loader.exec_module(panel)

ACC = {"name": "Sezer", "email": "sezer.dogru91@gmail.com"}


def _stage_main(script: str) -> str:
    """Birleşik scriptte aşama dosyasının stageMain gövdesi (aşama dosyası en sonda eklenir)."""
    return script[script.index("async function stageMain("):]


class AgentOffThenPanelOrderTests(unittest.TestCase):
    def test_video_agent_off_comes_before_panel(self):
        stage = _stage_main(build_bot("video"))
        self.assertLess(stage.index("ensureAgentOff()"), stage.index("applyVideoPanel("))

    def test_image_agent_off_then_image_panel_then_agent_on(self):
        stage = _stage_main(build_bot("image"))
        i_off = stage.index("ensureAgentOff()")
        i_panel = stage.index("applyImagePanel(")
        i_on = stage.index("ensureAgentMode()")
        self.assertLess(i_off, i_panel)
        self.assertLess(i_panel, i_on)

    def test_image_panel_only_returns_before_agent_is_turned_on(self):
        stage = _stage_main(build_bot("image"))
        self.assertLess(stage.index("task.panel_only"), stage.index("ensureAgentMode()"))

    def test_ensure_agent_off_checks_the_agent_box_itself(self):
        # Eski hata: ajan modunda da flow-prompt-box + editör bulunduğu için "normal kutu var" sanılıp ajan KAPATILMIYORDU.
        script = build_bot("video")
        body = script[script.index("async function ensureAgentOff()"):]
        body = body[: body.index("\n}\n")]
        self.assertIn("agentBoxOpen()", body)
        self.assertIn("flow-agent-mode-switch", body)
        self.assertNotIn("vEnsureNormalBox", script)

    def test_normal_box_excludes_base_box_inside_agent_box(self):
        script = build_bot("video")
        self.assertIn("!el.closest(AGENT_BOX_SEL)", script)

    def test_project_stage_does_not_load_panel_helpers(self):
        self.assertNotIn("ensureAgentOff", build_bot("project"))

    def test_project_stage_reports_success_or_failure_to_the_runner(self):
        script = build_bot("project")
        self.assertIn('type: "RESULT"', script)
        self.assertIn("Proje aşaması başarı sonucu döndürmedi.", script)
        self.assertNotIn('type: "DONE"', script)


@unittest.skipUnless(shutil.which("node"), "node yok: JS sözdizimi testi atlandı")
class BotScriptsAreValidJsTests(unittest.TestCase):
    def test_every_stage_script_passes_node_check(self):
        for task_type in ("image", "video", "project"):
            with self.subTest(task_type=task_type):
                with tempfile.TemporaryDirectory() as tmp:
                    path = os.path.join(tmp, f"bot_{task_type}.js")
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(build_bot(task_type))
                    proc = subprocess.run(
                        ["node", "--check", path], capture_output=True, text=True, encoding="utf-8", errors="replace"
                    )
                    self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])


class PanelTaskTests(unittest.TestCase):
    def _scenes_file(self, tmp):
        path = os.path.join(tmp, "gorseller.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("**SAHNE 1: Deneme**\n- **İngilizce:** `a test scene with @mandy`\n")
        return path

    def test_image_task_carries_panel_and_ui(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.multiple(config, IMAGE_SCENES_FILE=self._scenes_file(tmp), IMAGE_PANEL=True, IMAGE_PANEL_ONLY=False):
                task = image_stage.task_for(ACC)
        self.assertIs(task["panel"], True)
        self.assertNotIn("panel_only", task)
        self.assertIn("mode_regex", task["ui"])
        self.assertEqual(task["scene_count"], 1)

    def test_image_panel_can_be_switched_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.multiple(config, IMAGE_SCENES_FILE=self._scenes_file(tmp), IMAGE_PANEL=False, IMAGE_PANEL_ONLY=False):
                task = image_stage.task_for(ACC)
        self.assertIs(task["panel"], False)

    def test_image_panel_only_needs_no_scenes_file(self):
        with patch.multiple(config, IMAGE_SCENES_FILE=os.path.join("yok", "yok.txt"), IMAGE_PANEL=False, IMAGE_PANEL_ONLY=True):
            task = image_stage.task_for(ACC)
        self.assertIs(task["panel_only"], True)
        self.assertIs(task["panel"], True)   # panel-only'de panel her zaman çalışır
        self.assertEqual(task["type"], "image")

    def test_image_panel_selects_x4_for_few_scenes_and_x2_for_many(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.multiple(config, IMAGE_SCENES_FILE=self._scenes_file(tmp), IMAGE_PANEL=True, IMAGE_PANEL_ONLY=False, IMAGE_OUTPUT_COUNT=0):
                task = image_stage.task_for(ACC)
        self.assertIn("^x4$", task["ui"]["extra_regex"])          # tek sahne (< 50) -> x4
        with patch.multiple(config, IMAGE_OUTPUT_COUNT=0):
            many = image_stage.round_plan(60)["x"]                 # >= 50 sahne -> x2
            self.assertEqual(many, 2)
            self.assertIn("^x2$", image_stage.panel_ui(many)["extra_regex"])
            self.assertNotIn("^x4$", image_stage.panel_ui(many)["extra_regex"])
        with patch.multiple(config, IMAGE_OUTPUT_COUNT=1):        # elle verilen adet otomatiği ezer
            self.assertEqual(image_stage.panel_ui(4)["extra_regex"], ["^x1$"])

    def test_image_panel_only_selects_x4(self):
        with patch.multiple(config, IMAGE_PANEL_ONLY=True, IMAGE_OUTPUT_COUNT=0):
            task = image_stage.task_for(ACC)
        self.assertIn("^x4$", task["ui"]["extra_regex"])

    def test_video_panel_only_task_has_no_jobs(self):
        with patch.object(config, "VIDEO_PANEL_ONLY", True):
            task = video_stage.task_for(ACC)
        self.assertIs(task["panel_only"], True)
        self.assertEqual(task["jobs"], [])
        self.assertIn("mode_regex", task["ui"])


class PanelKillTests(unittest.TestCase):
    def test_kill_terminates_the_listener_process_tree(self):
        port = str(panel.ms.config.SERVER_PORT)
        netstat = SimpleNamespace(
            returncode=0,
            stdout=f"TCP 127.0.0.1:{port} 0.0.0.0:0 LISTENING 1234\r\n",
            stderr="",
        )
        terminated = SimpleNamespace(returncode=0, stdout="", stderr="")
        with (
            patch.object(panel.ms, "_running", return_value=False),
            patch.object(panel.subprocess, "run", side_effect=[netstat, terminated]) as run,
        ):
            result = panel.kill({})

        self.assertTrue(result["ok"])
        self.assertEqual(
            run.call_args_list[1].args[0],
            ["taskkill", "/F", "/T", "/PID", "1234"],
        )

    def test_kill_reports_taskkill_failures(self):
        port = str(panel.ms.config.SERVER_PORT)
        netstat = SimpleNamespace(
            returncode=0,
            stdout=f"TCP 127.0.0.1:{port} 0.0.0.0:0 LISTENING 1234\r\n",
            stderr="",
        )
        failure = SimpleNamespace(returncode=1, stdout="", stderr="Access is denied.")
        with (
            patch.object(panel.ms, "_running", return_value=False),
            patch.object(panel.subprocess, "run", side_effect=[netstat, failure]),
        ):
            result = panel.kill({})

        self.assertFalse(result["ok"])
        self.assertIn("Access is denied.", result["hata"])


class PanelKalanTests(unittest.TestCase):
    def test_kalan_tum_sahneler_secili_hesaplara_gider(self):
        ms = panel.ms
        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch.object(ms.plan.config, "DAGITIM_FILE", os.path.join(tmp, "dagitim.json")),
                patch.object(ms.plan.config, "DATA_DIR", tmp),
                patch.object(ms, "_running", return_value=False),
                patch.object(ms, "_port_busy", return_value=False),
                patch.object(ms, "_all_names", return_value=["a", "b", "c"]),
                patch.object(ms, "_scene_numbers", return_value=(list(range(1, 9)), None)),
                patch.object(ms, "_cfg", side_effect=lambda k: 2 if k == "VIDEO_JOBS_PER_ACCOUNT" else tmp),
            ):
                open(os.path.join(tmp, "1.mp4"), "w").close()
                eski = {"a": [1, 2], "b": [3, 4]}
                ms.plan.save(eski)
                ms.plan.save_state({"sonraki_sahne": 5, "dalga": 3, "sonraki_hesap": "a",
                                    "dalgalar": [{"dalga": 3, "hesaplar": eski}]})

                self.assertTrue(panel.kalanlari_dagit({"hesaplar": ["b", "c"], "test": True})["ok"])
                self.assertEqual(ms.plan.load(), eski)  # onizleme yazmaz

                # Planda olmayan 5+ sahneler de dagitilir; kapasite 2x2, gerisi sonraya kalir.
                self.assertTrue(panel.kalanlari_dagit({"hesaplar": ["b", "c"]})["ok"])
                self.assertEqual(ms.plan.load(), {"b": [2, 3], "c": [4, 5]})
                state = ms.plan.load_state()
                self.assertEqual((state["son_video"], state["sonraki_sahne"], state["kalan_aralik"]), (1, 6, "6-8"))
                self.assertEqual(state["dalgalar"][0]["hesaplar"], {"a": [1], "b": [2, 3], "c": [4, 5]})

                # Son video tasinsa da hatirlanir.
                os.remove(os.path.join(tmp, "1.mp4"))
                state["son_video"] = 5
                ms.plan.save_state(state)
                ms.plan.save({"a": [6]})
                panel.kalanlari_dagit({"hesaplar": ["a", "b", "c"]})
                self.assertEqual(sorted(n for l in ms.plan.load().values() for n in l), [6, 7, 8])


class PanelRegexTests(unittest.TestCase):
    """Regex'ler, DevTools kaydındaki (Recording_12_20_2026) gerçek düğme metinleriyle denenir."""

    def _m(self, pattern, text):
        return re.search(pattern, text, re.I) is not None

    def test_image_mode_regex_matches_resim_not_video(self):
        rx = config.IMAGE_UI["mode_regex"]
        self.assertTrue(self._m(rx, "Resim"))
        self.assertTrue(self._m(rx, "image Resim"))
        self.assertFalse(self._m(rx, "Video"))

    def test_video_mode_regex_matches_video_not_resim(self):
        rx = config.VIDEO_UI["mode_regex"]
        self.assertTrue(self._m(rx, "Video"))
        self.assertFalse(self._m(rx, "Resim"))

    def test_default_image_ui_touches_only_the_mode(self):
        ui = config._image_ui_rules({"IMAGE_MODEL_NAME": "", "IMAGE_ASPECT_RATIO": "", "IMAGE_OUTPUT_COUNT": 0})
        self.assertNotIn("model_regex", ui)
        self.assertNotIn("aspect_regex", ui)
        self.assertEqual(ui["extra_regex"], [])

    def test_image_ui_model_aspect_count_regexes(self):
        ui = config._image_ui_rules({"IMAGE_MODEL_NAME": "Nano Banana 3", "IMAGE_ASPECT_RATIO": "16:9", "IMAGE_OUTPUT_COUNT": 1})
        self.assertTrue(self._m(ui["model_regex"], "🍌 Nano Banana 3 arrow_drop_down"))
        self.assertFalse(self._m(ui["model_regex"], "Omni 1.2 Flash"))
        self.assertTrue(self._m(ui["aspect_regex"], "16:9arrow_drop_down"))
        self.assertFalse(self._m(ui["aspect_regex"], "16:9"))
        self.assertEqual(len(ui["extra_regex"]), 1)
        self.assertTrue(self._m(ui["extra_regex"][0], "x1"))
        self.assertFalse(self._m(ui["extra_regex"][0], "x2"))


if __name__ == "__main__":
    unittest.main()
