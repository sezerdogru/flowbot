import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import config
from core import scenes, store


class StoreTests(unittest.TestCase):
    def test_parallel_saves_do_not_lose_projects(self):
        with tempfile.TemporaryDirectory() as temp_dir, patch.object(config, "DATA_DIR", temp_dir):
            threads = [
                threading.Thread(target=store.save_project, args=(f"acc{i}", "london", f"https://flow/{i}"))
                for i in range(25)
            ]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            data = store.load()

        self.assertEqual(len(data), 25)
        self.assertEqual(data["acc7"]["london"], "https://flow/7")

    def test_corrupt_projects_file_raises_instead_of_being_reset(self):
        with tempfile.TemporaryDirectory() as temp_dir, patch.object(config, "DATA_DIR", temp_dir):
            path = os.path.join(temp_dir, "projects.json")
            with open(path, "w", encoding="utf-8") as file:
                file.write("{")
            with self.assertRaises(RuntimeError):
                store.save_project("a", "london", "https://flow/a")
            with open(path, encoding="utf-8") as file:
                self.assertEqual(file.read(), "{")

    def test_missing_projects_file_is_empty(self):
        with tempfile.TemporaryDirectory() as temp_dir, patch.object(config, "DATA_DIR", temp_dir):
            self.assertEqual(store.load(), {})
            self.assertIsNone(store.get_project_url("a", "london"))


class SceneHelperTests(unittest.TestCase):
    def test_parse_prompts_reads_english_field_per_scene(self):
        text = (
            "**SAHNE 1: A**\n- **Türkçe:** bir\n- **İngilizce:** `one`\n\n"
            "**SAHNE 2: B**\n- **Türkçe:** iki\n- **İngilizce:** `two`\n"
        )
        self.assertEqual(scenes.parse_prompts(text), {1: "one", 2: "two"})

    def test_scan_images_maps_scene_numbers_and_ignores_other_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            for name in ("1.jpg", "2.PNG", "10.webp", "cover.jpg", "notes.txt"):
                with open(os.path.join(temp_dir, name), "wb") as file:
                    file.write(b"x")
            found = scenes.scan_images(temp_dir)

        self.assertEqual(sorted(found), [1, 2, 10])
        self.assertTrue(found[2].endswith("2.PNG"))


if __name__ == "__main__":
    unittest.main()
