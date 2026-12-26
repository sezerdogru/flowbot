import os
import tempfile
import unittest
from unittest import mock

import mcp_server as m


def parti(a, b, etiket):
    return "\n----------\n".join(
        f"SCENE {n}: S{n} | @mandy\nDialogue:\n[0-4 s] @MANDY: Hi.\n{etiket}\n@mandy walks." for n in range(a, b + 1))


class PartiTests(unittest.TestCase):
    def test_partiler_birlesir(self):
        with tempfile.TemporaryDirectory() as d:
            g, v = os.path.join(d, "gorseller.txt"), os.path.join(d, "videolar.txt")
            with mock.patch.multiple(m, INPUT_DIR=d, GORSEL_FILE=g, VIDEO_FILE=v), \
                    mock.patch.object(m.plan.config, "DAGITIM_FILE", os.path.join(d, "dagitim.json")):
                def kaydet(a, b):
                    return m.sahneleri_kaydet(parti(a, b, "Start Image Prompt:"), parti(a, b, "Video Prompt:"))
                self.assertEqual(kaydet(1, 10)["sahne_sayisi"], 10)
                self.assertEqual(kaydet(11, 20)["sahne_sayisi"], 20)
                self.assertEqual(kaydet(11, 20)["sahne_sayisi"], 20)
                self.assertFalse(kaydet(31, 40)["ok"])


if __name__ == "__main__":
    unittest.main()
