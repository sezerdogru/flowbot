import unittest

from stages import image_stage


class ImageRoundPlanTests(unittest.TestCase):
    def test_few_scenes_use_x4_with_6_scenes_per_round(self):
        for count, rounds in ((1, 1), (6, 1), (30, 5), (49, 9)):
            plan = image_stage.round_plan(count)
            self.assertEqual((plan["x"], plan["tur_basina_sahne"], plan["tur_sayisi"]), (4, 6, rounds))
            self.assertIn("x4", plan["pre"])

    def test_many_scenes_use_x2_with_12_scenes_per_round(self):
        for count, rounds in ((50, 5), (100, 9)):
            plan = image_stage.round_plan(count)
            self.assertEqual((plan["x"], plan["tur_basina_sahne"], plan["tur_sayisi"]), (2, 12, rounds))
            self.assertIn("x2", plan["pre"])


if __name__ == "__main__":
    unittest.main()
