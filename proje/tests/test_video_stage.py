import os
import tempfile
import unittest
from unittest.mock import patch

import config
from stages.video_stage import _auto_load


class VideoSceneFileTests(unittest.TestCase):
    def test_video_scenes_match_numbered_images_from_video_scene_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_dir = os.path.join(temp_dir, "images")
            os.makedirs(image_dir)
            image_paths = [
                os.path.join(image_dir, "1.jpg"),
                os.path.join(image_dir, "2.png"),
            ]
            for path in image_paths:
                with open(path, "wb") as image:
                    image.write(b"image")

            video_scenes = os.path.join(temp_dir, "videolar.txt")
            image_scenes = os.path.join(temp_dir, "gorseller.txt")
            with open(video_scenes, "w", encoding="utf-8") as file:
                file.write(
                    "**SAHNE 1: Birinci**\n- **İngilizce:** `first video prompt`\n"
                    "**SAHNE 2: İkinci**\n- **İngilizce:** `second video prompt`\n"
                )
            with open(image_scenes, "w", encoding="utf-8") as file:
                file.write("**SAHNE 1: Birinci**\n- **İngilizce:** `wrong image prompt`\n")

            with patch.multiple(
                config,
                VIDEO_IMAGES_DIR=image_dir,
                VIDEO_SCENES_FILE=video_scenes,
                IMAGE_SCENES_FILE=image_scenes,
                VIDEO_AUTO_ACCOUNTS=["kaplan"],
                VIDEO_JOBS_PER_ACCOUNT=2,
                VIDEO_PROMPT_PRE="",
                VIDEO_PROMPT_POST="",
            ):
                jobs = _auto_load()["kaplan"]

            self.assertEqual([job["image"] for job in jobs], image_paths)
            self.assertEqual(
                [job["prompt"] for job in jobs],
                ["first video prompt", "second video prompt"],
            )


if __name__ == "__main__":
    unittest.main()
