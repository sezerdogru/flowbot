"""SCENE N: biçimi (yeni girdi dosyaları) için sahne sayımı ve video promptu ayrıştırma."""
import unittest

from core.scenes import count_scenes, parse_prompts, split_scenes, strip_dialogue

GORSEL = "SCENE 1: Kanca (00:00 - 00:08 | 8 sn) | @mandy\n\nStart Scene Görsel Promptu (EN):\nA.\n\n----------\n\nSCENE 2: Avlu | @mandy\n\nStart Scene Görsel Promptu (EN):\nB.\n"
VIDEO = (
    "SCENE 1: Kanca | @mandy\n\nVideo Hareket Promptu (EN):\nEight second clip one.\n\n----------\n\n"
    "SCENE 2: Avlu | @mandy\n\nVideo Hareket Promptu (EN):\nEight second clip two.\n"
)


class SceneFormatTests(unittest.TestCase):
    def test_counts_new_scene_format(self):
        self.assertEqual(count_scenes(GORSEL), 2)
        self.assertEqual(split_scenes(GORSEL)[0].splitlines()[0][:7], "SCENE 1")

    def test_counts_old_sahne_format(self):
        self.assertEqual(count_scenes("**SAHNE 1: a**\nx\n**SAHNE 2: b**\ny"), 2)

    def test_no_heading_falls_back_to_one(self):
        self.assertEqual(count_scenes("sadece düz metin"), 1)

    def test_video_prompts_new_format(self):
        self.assertEqual(parse_prompts(VIDEO), {1: "Eight second clip one.", 2: "Eight second clip two."})

    def test_video_prompt_with_dialogue(self):
        text = 'SCENE 1: a | @mandy\nDialogue:\n[0-4 s] @MANDY: Hi.\nVideo Prompt:\nShe walks.\n'
        self.assertEqual(parse_prompts(text), {1: 'She walks. Dialogue: [0-4 s] @mandy: "Hi."'})

    def test_image_text_has_no_dialogue(self):
        text = 'SCENE 1: a\nDialogue:\n[0-4 s] @MANDY: Hi.\nStart Image Prompt:\nA deck.\n'
        self.assertEqual(strip_dialogue(text), 'SCENE 1: a\nStart Image Prompt:\nA deck.\n')


if __name__ == "__main__":
    unittest.main()
