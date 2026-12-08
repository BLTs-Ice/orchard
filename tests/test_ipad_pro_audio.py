"""The iPad Pro 9.7-inch sound cards have UCM profiles: speakers at the
iOS amp gain, headphones that only win while plugged in."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
UCM = ROOT / 'system/defaults/usr/share/alsa/ucm2'
AMPS = ('CN Left', 'CN Right', 'FH Left', 'FH Right')


def verb(card):
    return UCM / re.search(r'File "/([^"]+)"', (UCM / 'conf.d' / card).read_text()).group(1)


class IpadProAudio(unittest.TestCase):
    def test_the_speakers_raise_all_four_amps_to_the_ios_gain(self):
        text = verb('S8001_Speakers/S8001 Speakers.conf').read_text()
        for amp in AMPS:
            with self.subTest(amp=amp):
                self.assertIn(f'cset "name=\'{amp} Speaker Volume\' 22"', text)
        self.assertIn('PlaybackChannels 4', text)

    def test_the_headphones_follow_the_jack_and_outrank_the_speakers(self):
        headphones = verb('simple-card/iPad Pro Headphones.conf').read_text()
        speakers = verb('S8001_Speakers/S8001 Speakers.conf').read_text()
        self.assertIn('JackControl "cs42l83.2-0048-jack Jack"', headphones)
        priority = lambda text: int(re.search(r'PlaybackPriority (\d+)', text).group(1))
        self.assertGreater(priority(headphones), priority(speakers))


if __name__ == '__main__':
    unittest.main()
