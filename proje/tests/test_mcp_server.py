import json
import os
import re
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import config
import mcp_server
from core import plan
from stages import image_stage, video_stage


def scene_files(count=4):
    images = []
    videos = []
    for number in range(1, count + 1):
        heading = f"**SAHNE {number}: Scene {number}**"
        images.append(
            f"{heading}\n- **Türkçe:** Görsel {number}.\n"
            f"- **İngilizce:** `A still frame for scene {number}.`"
        )
        videos.append(
            f"{heading}\n- **Türkçe:** Video {number}.\n"
            f"- **İngilizce:** `@mandy says: \"Scene {number}.\" A continuous action for scene {number}.`"
        )
    return "\n\n".join(images), "\n\n".join(videos)


def scene_batch(start, count):
    images = []
    videos = []
    for number in range(start, start + count):
        heading = f"SCENE {number}: Scene {number} | @mandy"
        images.append(
            f"{heading}\nStart Image Prompt:\nA still frame of @mandy in scene {number}."
        )
        videos.append(
            f'{heading}\nDialogue:\n[0-4 s] @MANDY: Scene {number}.\n'
            f"Video Prompt:\n@mandy performs one continuous action in scene {number}."
        )
    return "\n\n----------\n\n".join(images), "\n\n----------\n\n".join(videos)


class MCPWorkflowTests(unittest.TestCase):
    def test_ten_scene_batches_recalculate_from_last_video_and_account_config(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_file = os.path.join(temp_dir, "gorseller.txt")
            video_file = os.path.join(temp_dir, "videolar.txt")
            plan_file = os.path.join(temp_dir, "dagitim.json")
            accounts = [f"hesap{i}" for i in range(1, 9)]
            first_images, first_videos = scene_batch(1, 10)
            next_images, next_videos = scene_batch(11, 10)
            with (
                patch.object(mcp_server, "INPUT_DIR", temp_dir),
                patch.object(mcp_server, "GORSEL_FILE", image_file),
                patch.object(mcp_server, "VIDEO_FILE", video_file),
                patch.object(mcp_server, "_all_names", return_value=accounts),
                patch.multiple(
                    config,
                    ACCOUNTS=[{"name": name} for name in accounts],
                    DATA_DIR=temp_dir,
                    DAGITIM_FILE=plan_file,
                    VIDEO_JOBS_PER_ACCOUNT=2,
                ),
                patch.object(mcp_server, "_launch", return_value={"ok": True, "pid": 123}),
            ):
                first = mcp_server.senaryo_akisini_baslat(first_images, first_videos)
                second = mcp_server.senaryo_akisini_baslat(next_images, next_videos)
                state = plan.load_state()

        self.assertEqual(
            first["dagitim"]["dagitim"],
            {accounts[i]: [2 * i + 1, 2 * i + 2] for i in range(5)},
        )
        self.assertEqual(
            second["dagitim"]["dagitim"],
            {accounts[i]: [2 * i + 11, 2 * i + 12] for i in range(5)},
        )
        self.assertEqual(state, {"son_video": 0})

    def test_legacy_state_is_replaced_by_only_the_last_video_number(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan_file = os.path.join(temp_dir, "dagitim.json")
            accounts = ["Sezer", "kaplan", "kvedit", "harfrakamnoktalama1", "hun91", "hun16", "slifegif", "hun9136"]
            with patch.object(config, "DAGITIM_FILE", plan_file):
                plan.save_state({
                    "sonraki_sahne": 29,
                    "dalga": 2,
                    "dalgalar": [
                        {"dalga": 2, "hesaplar": {name: [i, i + 1] for i, name in zip(range(15, 29, 2), accounts[:7])}}
                    ],
                })
                plan.start_batch(list(range(1, 11)))
                assignment, state = plan.next_wave(list(range(1, 11)), accounts, 2)

        self.assertEqual(
            assignment,
            {
                "Sezer": [1, 2],
                "kaplan": [3, 4],
                "kvedit": [5, 6],
                "harfrakamnoktalama1": [7, 8],
                "hun91": [9, 10],
            },
        )
        self.assertEqual(state["son_video"], 0)

    def test_selected_accounts_cycle_only_among_themselves(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            accounts = [f"hesap{i}" for i in range(1, 9)]
            with patch.object(config, "DAGITIM_FILE", os.path.join(temp_dir, "dagitim.json")):
                _, state = plan.next_wave(list(range(1, 5)), accounts[:2], 2, ring=accounts)

        self.assertEqual(state["sonraki_hesap"], "hesap1")

    def test_projects_always_check_every_config_account_without_distribution_or_cached_url_filter(self):
        accounts = ["Sezer", "last"]
        with (
            patch.object(mcp_server, "_all_names", return_value=accounts),
            patch.object(mcp_server, "_missing_projects", side_effect=AssertionError("cached URLs must not skip accounts")),
            patch.object(mcp_server, "proje_baslat", return_value={"ok": True, "hesaplar": accounts}) as start,
        ):
            result = mcp_server.proje_olustur()

        self.assertTrue(result["ok"])
        start.assert_called_once_with(hesaplar=accounts, aralik_sn=0.0)

    def test_project_launch_uses_all_accounts_in_parallel(self):
        accounts = ["Sezer", "kaplan", "last"]
        with (
            patch.object(mcp_server, "_all_names", return_value=accounts),
            patch.object(mcp_server, "_running", return_value=False),
            patch.object(mcp_server, "_port_busy", return_value=False),
            patch.object(mcp_server.subprocess, "Popen", return_value=SimpleNamespace(pid=123)) as popen,
            patch.dict(mcp_server._state, {"proc": None, "stage": None, "started": None, "cmd": None}),
        ):
            result = mcp_server.proje_baslat()

        self.assertTrue(result["ok"])
        self.assertEqual(result["hesaplar"], accounts)
        self.assertEqual(result["paralel"], len(accounts))
        self.assertIn(str(len(accounts)), popen.call_args.args[0])

    def test_account_selection_deduplicates_names_and_rejects_invalid_stagger(self):
        names, error = mcp_server._check_names(["a", "a", "b"], ["a", "b"])
        self.assertEqual(names, ["a", "b"])
        self.assertIsNone(error)

        with patch.object(mcp_server, "_running", return_value=False), patch.object(mcp_server, "_port_busy") as port_busy:
            result = mcp_server._launch("image", ["a"], aralik_sn=float("inf"))

        self.assertFalse(result["ok"])
        self.assertIn("aralik_sn", result["hata"])
        port_busy.assert_not_called()

    def test_image_launch_uses_default_run_entrypoint_and_sezer_only(self):
        with (
            patch.object(mcp_server, "_running", return_value=False),
            patch.object(mcp_server, "_port_busy", return_value=False),
            patch.object(mcp_server.subprocess, "Popen", return_value=SimpleNamespace(pid=123)) as popen,
            patch.dict(mcp_server._state, {"proc": None, "stage": None, "started": None, "cmd": None}),
        ):
            result = mcp_server._launch("image", ["Sezer"], ["--karakter", "mandy"])

        self.assertTrue(result["ok"])
        self.assertEqual(
            popen.call_args.args[0],
            [mcp_server.PY, "run.py", "--parallel", "1", "--stagger", "5.0", "--only", "Sezer",
             "--karakter", "mandy"],
        )

    def test_scenario_tool_saves_pair_and_starts_all_projects_after_distribution(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_file = os.path.join(temp_dir, "gorseller.txt")
            video_file = os.path.join(temp_dir, "videolar.txt")
            plan_file = os.path.join(temp_dir, "dagitim.json")
            image_text, video_text = scene_files()
            accounts = [{"name": "Sezer"}, {"name": "b"}]
            image_dir = os.path.join(temp_dir, "numbered-images")
            os.makedirs(image_dir)
            for number in range(1, 5):
                with open(os.path.join(image_dir, f"{number}.jpg"), "wb") as file:
                    file.write(b"image")

            with (
                patch.object(mcp_server, "INPUT_DIR", temp_dir),
                patch.object(mcp_server, "GORSEL_FILE", image_file),
                patch.object(mcp_server, "VIDEO_FILE", video_file),
                patch.multiple(
                    config,
                    ACCOUNTS=accounts,
                    DATA_DIR=temp_dir,
                    DAGITIM_FILE=plan_file,
                    IMAGE_SCENES_FILE=image_file,
                    VIDEO_SCENES_FILE=video_file,
                    VIDEO_IMAGES_DIR=image_dir,
                    VIDEO_PROMPT_PRE="",
                    VIDEO_PROMPT_POST="",
                ),
                patch.object(mcp_server, "_launch", return_value={"ok": True, "pid": 123}) as launch,
            ):
                result = mcp_server.senaryo_akisini_baslat(image_text, video_text)
                plan_data = plan.load()
                image_accounts = image_stage.accounts()
                image_scenes = image_stage._scenes()
                video_jobs = video_stage._plan_load()

            self.assertTrue(result["ok"])
            self.assertEqual(result["dagitim"]["dagitim"], {"Sezer": [1, 2], "b": [3, 4]})
            self.assertEqual(launch.call_args.args[:2], ("project", ["Sezer", "b"]))
            self.assertTrue(os.path.isfile(image_file))
            self.assertTrue(os.path.isfile(video_file))
            self.assertEqual(plan_data, {"Sezer": [1, 2], "b": [3, 4]})
            self.assertEqual([account["name"] for account in image_accounts], ["Sezer"])
            for number in range(1, 5):
                self.assertIn(f"SAHNE {number}:", image_scenes)
            self.assertEqual([job["image"].split(os.sep)[-1] for job in video_jobs["Sezer"]], ["1.jpg", "2.jpg"])

    def test_gorsel_starts_all_image_scenes_on_sezer(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_file = os.path.join(temp_dir, "gorseller.txt")
            image_text, _ = scene_files()
            with open(image_file, "w", encoding="utf-8") as file:
                file.write(image_text)

            with (
                patch.object(mcp_server, "GORSEL_FILE", image_file),
                patch.object(mcp_server, "_all_names", return_value=["Sezer", "b"]),
                patch.object(mcp_server, "_missing_projects", return_value=[]),
                patch.object(mcp_server, "_launch", return_value={"ok": True}) as launch,
            ):
                result = mcp_server.gorsel()

            self.assertTrue(result["ok"])
            self.assertEqual(launch.call_args.args[:2], ("image", ["Sezer"]))

    def test_video_starts_accounts_and_scenes_from_distribution_plan(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan_file = os.path.join(temp_dir, "dagitim.json")
            image_dir = os.path.join(temp_dir, "images")
            os.makedirs(image_dir)
            for number in (1, 2, 3):
                with open(os.path.join(image_dir, f"{number}.jpg"), "wb") as file:
                    file.write(b"image")
            with open(plan_file, "w", encoding="utf-8") as file:
                json.dump({"hesaplar": {"Sezer": [1, 2], "b": [3]}}, file)

            with (
                patch.multiple(config, DAGITIM_FILE=plan_file, VIDEO_IMAGES_DIR=image_dir),
                patch.object(mcp_server, "_missing_projects", return_value=[]),
                patch.object(mcp_server, "_launch", return_value={"ok": True}) as launch,
            ):
                result = mcp_server.video()

            self.assertTrue(result["ok"])
            self.assertEqual(launch.call_args.args[:2], ("video", ["Sezer", "b"]))

    def test_scenario_tool_rejects_mismatched_scene_numbers_without_writing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_file = os.path.join(temp_dir, "gorseller.txt")
            video_file = os.path.join(temp_dir, "videolar.txt")
            plan_file = os.path.join(temp_dir, "dagitim.json")
            image_text, video_text = scene_files()
            video_text = video_text.replace("SAHNE 4:", "SAHNE 5:", 1)

            with (
                patch.object(mcp_server, "INPUT_DIR", temp_dir),
                patch.object(mcp_server, "GORSEL_FILE", image_file),
                patch.object(mcp_server, "VIDEO_FILE", video_file),
                patch.multiple(config, ACCOUNTS=[{"name": "a"}], DATA_DIR=temp_dir, DAGITIM_FILE=plan_file),
            ):
                result = mcp_server.senaryo_akisini_baslat(image_text, video_text)

            self.assertFalse(result["ok"])
            self.assertFalse(os.path.exists(image_file))
            self.assertFalse(os.path.exists(video_file))
            self.assertEqual(result["adim"], "sahne doğrulama")

    def test_video_settings_are_persisted_and_build_matching_ui_rules(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_file = os.path.join(temp_dir, "ayarlar.json")
            with patch.multiple(config, DATA_DIR=temp_dir, AYARLAR_FILE=settings_file):
                result = mcp_server.video_ayarlari(cozunurluk="720p", sure_sn=6, model="Veo 3.1")
                with open(settings_file, encoding="utf-8") as file:
                    stored = json.load(file)
                reset = mcp_server.video_ayarlari(sifirla=True)

            self.assertTrue(result["ok"])
            self.assertEqual(result["video"]["cozunurluk"], "720p")
            self.assertEqual(result["video"]["sure_sn"], 6)
            self.assertEqual(result["video"]["model"], "Veo 3.1")
            self.assertIn("VIDEO_RESOLUTION", stored)
            self.assertTrue(any(re.search(rx, "720p") for rx in result["uygulanan_VIDEO_UI"]["extra_regex"]))
            self.assertTrue(any(re.search(rx, "6 sn.") for rx in result["uygulanan_VIDEO_UI"]["extra_regex"]))
            self.assertIn("Veo", result["uygulanan_VIDEO_UI"]["model_regex"])
            self.assertEqual(reset["video"], config.VIDEO_DEFAULT_SETTINGS)

    def test_dagitim_runs_one_wave_per_call_and_notes_where_it_stopped(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_file = os.path.join(temp_dir, "gorseller.txt")
            video_file = os.path.join(temp_dir, "videolar.txt")
            plan_file = os.path.join(temp_dir, "dagitim.json")
            image_text, video_text = scene_files(5)
            with (
                patch.object(mcp_server, "INPUT_DIR", temp_dir),
                patch.object(mcp_server, "GORSEL_FILE", image_file),
                patch.object(mcp_server, "VIDEO_FILE", video_file),
                patch.multiple(
                    config,
                    ACCOUNTS=[{"name": "a"}, {"name": "b"}],
                    DATA_DIR=temp_dir,
                    DAGITIM_FILE=plan_file,
                    VIDEO_JOBS_PER_ACCOUNT=1,
                ),
            ):
                self.assertTrue(mcp_server.sahneleri_kaydet(image_text, video_text)["ok"])
                first = mcp_server.sahneleri_dagit()
                note_after_first = plan.load_state()
                second = mcp_server.sahneleri_dagit()
                third = mcp_server.sahneleri_dagit()
                finished = mcp_server.sahneleri_dagit()
                restarted = mcp_server.sahneleri_dagit(bastan=True)

            self.assertEqual(first["dagitim"], {"a": [1], "b": [2]})
            self.assertEqual((first["sonraki_sahne"], first["kalan_sahne"], first["kalan_aralik"]), (3, 3, "3-5"))
            self.assertEqual(note_after_first, {"son_video": 0})
            self.assertEqual(second["dagitim"], {"a": [3], "b": [4]})
            self.assertEqual(third["dagitim"], {"a": [5]})
            self.assertEqual(third["kalan_sahne"], 0)
            self.assertTrue(finished["tamamlandi"])
            self.assertEqual(restarted["dagitim"], {"a": [1], "b": [2]})

    def test_dagitim_preview_uses_selected_accounts_without_writing_state(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan_file = os.path.join(temp_dir, "dagitim.json")
            with (
                patch.object(mcp_server, "_scene_numbers", return_value=([1, 2, 3], None)),
                patch.object(mcp_server, "_all_names", return_value=["a", "b"]),
                patch.multiple(
                    config,
                    ACCOUNTS=[{"name": "a"}, {"name": "b"}],
                    DATA_DIR=temp_dir,
                    DAGITIM_FILE=plan_file,
                    VIDEO_JOBS_PER_ACCOUNT=1,
                ),
            ):
                preview = mcp_server.dagitim_onizle(["b"])

            self.assertEqual(preview["dagitim"], {"b": [1]})
            self.assertFalse(os.path.exists(plan_file))
            self.assertFalse(os.path.exists(os.path.join(temp_dir, "dagitim_durum.json")))

    def test_next_wave_uses_saved_video_number_and_config_account_order(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan_file = os.path.join(temp_dir, "dagitim.json")
            accounts = ["Sezer", "kaplan", "kvedit", "harfrakamnoktalama1", "hun91", "hun16", "slifegif", "hun9136"]
            with patch.object(config, "DAGITIM_FILE", plan_file):
                plan.save_state({
                    "son_video": 10,
                })
                assignment, state = plan.next_wave(list(range(11, 21)), accounts, 2)

        self.assertEqual(
            assignment,
            {
                "Sezer": [11, 12],
                "kaplan": [13, 14],
                "kvedit": [15, 16],
                "harfrakamnoktalama1": [17, 18],
                "hun91": [19, 20],
            },
        )
        self.assertEqual(state["son_video"], 10)

    def test_next_wave_ignores_legacy_account_cursor_fields(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan_file = os.path.join(temp_dir, "dagitim.json")
            accounts = ["Sezer", "kaplan", "kvedit", "harfrakamnoktalama1", "hun91", "hun16", "slifegif", "hun9136"]
            with patch.object(config, "DAGITIM_FILE", plan_file):
                plan.save_state({
                    "son_video": 10,
                    "sonraki_sahne": 15,
                    "son_hesap": "kaplan",
                    "sonraki_hesap": "hun16",
                    "hesap_sirasi": accounts,
                })
                assignment, state = plan.next_wave(list(range(11, 21)), accounts, 2)

        self.assertEqual(
            assignment,
            {
                "Sezer": [11, 12],
                "kaplan": [13, 14],
                "kvedit": [15, 16],
                "harfrakamnoktalama1": [17, 18],
                "hun91": [19, 20],
            },
        )
        self.assertEqual(state["son_video"], 10)

    def test_invalid_distribution_plan_fails_instead_of_falling_back(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan_file = os.path.join(temp_dir, "dagitim.json")
            with open(plan_file, "w", encoding="utf-8") as file:
                file.write("{")
            with patch.object(config, "DAGITIM_FILE", plan_file):
                with self.assertRaises(RuntimeError):
                    plan.load()


if __name__ == "__main__":
    unittest.main()
