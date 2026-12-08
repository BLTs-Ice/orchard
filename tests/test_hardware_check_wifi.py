"""Exercise the RAM hardware-check Wi-Fi report without a real interface."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = (Path(__file__).resolve().parents[1] /
          'examples/hardware-check/rootfs/usr/bin/hardware-check')
PAYLOAD = 'fixture payload'
SHA256 = hashlib.sha256(PAYLOAD.encode()).hexdigest()


class HardwareCheckWifi(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / 'net' / 'wlan0').mkdir(parents=True)
        (self.root / 'run').mkdir()
        (self.root / 'wpa.conf').touch()
        (self.root / 'routes').write_text(
            'default via 172.16.42.2 dev usb0\n'
            'default via 192.0.2.1 dev wlan0 metric 200\n')
        # Execute the real function definitions, not the script's main
        # dispatch. All network operations are fixture shell functions.
        source = SCRIPT.read_text()
        definitions, marker, _ = source.partition('case "${1:-all}" in')
        self.assertTrue(marker)
        self.definitions = definitions.replace(
            '/sys/class/net', str(self.root / 'net')).replace(
            '/run/', str(self.root / 'run') + '/')

    def report(self, *, download=False, expected=None, rc=0):
        config = self.root / 'download.conf'
        config.write_text(
            ('DOWNLOAD_URL=http://fixture.invalid/payload\n' if download else '')
            + (f'DOWNLOAD_SHA256={expected}\n' if expected else ''))
        fake = r'''
WIFI_CONFIG="$FIXTURE/wpa.conf"
DOWNLOAD_CONFIG="$FIXTURE/download.conf"
sleep() { :; }
uptime_s() { echo 1; }
dmesg() { echo 'brcmf_c_preinit_dcmds: Firmware fixture'; }
ip() {
    case "$*" in
        'link set wlan0 up') return 0 ;;
        '-4 addr show wlan0') echo 'inet 192.0.2.2/24' ;;
        'route') cat "$FIXTURE/routes" ;;
        *) echo "unexpected ip: $*" >&2; return 2 ;;
    esac
}
iw() {
    case "$*" in
        'dev wlan0 scan') echo 'BSS fixture' ;;
        'dev wlan0 link') echo 'Connected to fixture' ;;
        *) return 2 ;;
    esac
}
wpa_supplicant() { :; }
udhcpc() { :; }
ping() {
    printf '%s\n' "$*" >> "$FIXTURE/ping"
    return 0
}
timeout() {
    case "$*" in
        '60 wget -q -O - http://fixture.invalid/payload')
            printf '%s' "$PAYLOAD"
            return "$DOWNLOAD_RC"
            ;;
        *) echo "unexpected timeout: $*" >&2; return 2 ;;
    esac
}
check_wifi
'''
        env = dict(os.environ, FIXTURE=str(self.root), PAYLOAD=PAYLOAD,
                   DOWNLOAD_RC=str(rc))
        result = subprocess.run(['sh', '-c', self.definitions + fake],
                                env=env, capture_output=True, text=True,
                                timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        return (self.root / 'run/hardware-check.txt').read_text()

    def test_gateway_is_the_wireless_route_and_ping_uses_that_interface(self):
        report = self.report()
        self.assertIn('[PASS] ping gateway 192.0.2.1', report)
        args = (self.root / 'ping').read_text().split()
        self.assertIn('-I', args)
        self.assertEqual(args[args.index('-I') + 1], 'wlan0')
        self.assertEqual(args[-1], '192.0.2.1')

    def test_no_wireless_default_route_does_not_ping_usb_gateway(self):
        (self.root / 'routes').write_text('default via 172.16.42.2 dev usb0\n')
        report = self.report()
        self.assertIn('[FAIL] ping gateway none', report)
        self.assertFalse((self.root / 'ping').exists())

    def test_failed_download_is_not_a_pass_without_a_checksum(self):
        report = self.report(download=True, rc=124)
        self.assertEqual(report.count('[FAIL] download '), 5, report)
        self.assertNotIn('[PASS] download ', report)

    def test_failed_download_is_not_a_pass_even_with_matching_bytes(self):
        report = self.report(download=True, expected=SHA256, rc=1)
        self.assertEqual(report.count('[FAIL] download '), 5, report)
        self.assertNotIn('[PASS] download ', report)

    def test_successful_download_with_expected_checksum_passes(self):
        report = self.report(download=True, expected=SHA256)
        self.assertEqual(report.count('[PASS] download '), 5, report)
        self.assertNotIn('[FAIL] download ', report)

    def test_download_receipt_does_not_claim_wireless_transport(self):
        report = self.report(download=True, expected=SHA256)
        self.assertIn('download uses system routing; WLAN transport not verified', report)

    def test_successful_download_with_wrong_checksum_fails(self):
        report = self.report(download=True, expected='0' * 64)
        self.assertEqual(report.count('[FAIL] download '), 5, report)
        self.assertNotIn('[PASS] download ', report)


if __name__ == '__main__':
    unittest.main()
