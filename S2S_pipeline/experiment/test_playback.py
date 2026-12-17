"""Offline tests of the sample ledger."""
import unittest
from .playback import Playback, Phase


class LedgerTests(unittest.TestCase):
    def test_timing_is_not_proof(self):
        a = Playback()
        t = a.begin("task")
        a.push_pcm(t, bytes(44100))
        a.close_unit(t, "test")
        a.finish_sending(t)
        self.assertEqual(a.estimate_seconds(), 1)
        self.assertEqual(a.committed, "")
        self.assertTrue(a.report(t, 22049))
        self.assertEqual(a.committed, "")
        self.assertTrue(a.report(t, 22050))
        self.assertEqual(a.phase, Phase.DONE)
        self.assertEqual(a.committed, "test")

    def test_bad_ack(self):
        a = Playback()
        t = a.begin("task")
        a.push_pcm(t, bytes(240))
        a.report(t, 36)
        for value in (-1, 35, 130, 7.5, None, True):
            self.assertFalse(a.report(t, value))
        self.assertEqual(a.ack, 36)
        self.assertFalse(a.report(t+1, 90))
        with self.assertRaises(ValueError):
            a.finish_sending(t)

    def test_cut_before_ack(self):
        a = Playback()
        t = a.begin("ask")
        a.push_pcm(t, bytes(22050))
        a.close_unit(t, "first")
        a.push_pcm(t, bytes(22050))
        a.close_unit(t, "second")
        a.report(t, 18000)
        a.overlap(t, 10000)
        a.report(t, 22050)
        a.finish_sending(t)
        a.decide(t, "pause")
        self.assertEqual(a.committed, "")
        self.assertFalse(a.report(t, 22050))
        self.assertEqual(a.pending, ("first", "second"))

    def test_hold_recovery(self):
        a = Playback()
        t = a.begin("task")
        a.push_pcm(t, bytes(200))
        a.overlap(t, 0)
        a.close_unit(t, "test")
        a.finish_sending(t)
        a.report(t, 100)
        self.assertEqual(a.committed, "")
        a.decide(t, "continue")
        self.assertEqual(a.phase, Phase.DONE)
        self.assertEqual(a.committed, "test")
