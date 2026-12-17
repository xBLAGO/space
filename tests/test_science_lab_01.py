"""Reproduce the synthetic four-person lab without a server or a model."""

import json
import unittest
from html import unescape
from pathlib import Path

from lab.science01 import blago_lab_01 as lab


LAB = Path(lab.__file__).resolve().parent


class ScienceLab01Tests(unittest.TestCase):
    def test_all_graphs_and_all_local_maxima(self):
        # census() also compares augmenting paths with exhaustive search for
        # every starting plan, including ties and the completely empty graph.
        counts = lab.census()
        self.assertEqual(counts, json.loads((LAB / "counts.json").read_text(encoding="utf-8")))
        self.assertEqual(counts["matrices"], 2**16)
        self.assertEqual(counts["starting_plans"], 112896)
        self.assertEqual(counts["more"] + counts["equal"], 2**16)
        self.assertEqual(counts["more"], 38917)
        self.assertEqual(counts["naive_lost_with_gain"], 1480)

    def test_withdrawal_and_equipment_change(self):
        old = (0, 1, 2, lab.EMPTY)
        for permissions in range(8):
            for key in (False, True):
                with self.subTest(permissions=permissions, key=key):
                    mask = 0x1421
                    for person, slot in enumerate((2, 3, 1)):
                        if permissions & (1 << person):
                            mask |= 1 << (4 * person + slot)
                    if key:
                        mask |= 1 << 15
                    result = lab.study(mask, initial_mask=0x16A5)
                    self.assertEqual(result["initial"], old)
                    expected = old
                    if key:
                        expected = (0, 1, 2, 3)
                    elif permissions == 7:
                        expected = (2, 3, 1, 0)
                    self.assertEqual(result["protected"], expected)
                    self.assertEqual(result["moves"], 3 if permissions == 7 and not key else 0)
        self.assertEqual(lab.study(0x96A5)["local"], 4)

    def test_equal_totals_can_hide_loss_of_a_promised_place(self):
        result = lab.study(0x1424)
        self.assertEqual((result["local"], result["network"]), (2, 3))
        self.assertEqual(result["initial"], (4, 1, 2, 4))
        self.assertEqual(result["naive"], (2, 1, 4, 0))
        self.assertEqual(result["protected"], (4, 1, 2, 0))
        self.assertTrue(result["naive_lost"])

    def test_removed_local_option_is_outside_the_model(self):
        with self.assertRaises(AssertionError):
            lab.study(0, initial_mask=1)

    def test_offline_page_matches_the_checked_script_and_counts(self):
        page = (LAB / "BLAGO_Lab_01.html").read_text(encoding="utf-8")
        embedded = page.split('<pre id="python">', 1)[1].split("</pre>", 1)[0]
        self.assertEqual(unescape(embedded), Path(lab.__file__).read_text(encoding="utf-8"))
        reference, _ = json.JSONDecoder().raw_decode(page.split("reference=", 1)[1])
        self.assertEqual(reference, json.loads((LAB / "counts.json").read_text(encoding="utf-8")))
