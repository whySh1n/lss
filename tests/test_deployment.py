"""The published deployment templates must stay safe defaults."""
import ipaddress
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def denied_ranges():
    text = (ROOT / "deployment/turnserver.conf.example").read_text()
    for line in text.splitlines():
        if line.startswith("denied-peer-ip="):
            first, _, last = line.partition("=")[2].partition("-")
            low, high = map(ipaddress.ip_address, (first, last or first))
            assert low <= high
            yield low, high


@pytest.mark.parametrize("address, denied", [
    ("10.1.2.3", True), ("127.0.0.1", True), ("169.254.169.254", True),
    ("198.18.0.1", True), ("::", True), ("::1", True), ("::ffff:127.0.0.1", True),
    ("64:ff9b::7f00:1", True), ("2002:7f00:1::", True), ("fd00::1", True),
    ("8.8.8.8", False), ("2606:4700::1111", False), ("2001:4860:4860::8888", False),
])
def test_turn_relay_cannot_reach_internal_addresses(address, denied):
    ip = ipaddress.ip_address(address)
    hit = any(low.version == ip.version and low <= ip <= high
              for low, high in denied_ranges())
    assert hit is denied


def test_installer_uses_audited_versions():
    assert "deployment/requirements-calls.txt" in (ROOT / "install.sh").read_text()
