"""The instructions of the agent are versioned (RGB-42): each run records which ones it used."""

import hashlib

from backend.app.weekly_report.application.instructions import (
    INSTRUCTIONS,
    INSTRUCTIONS_VERSION,
)
from backend.app.weekly_report.domain.packet import Section

# Changing the text means publishing another version: add its line here, never edit an old one.
PUBLISHED = {
    "weekly-report/1": "31c08577aac7d05f8ae05a11d2cfdd2bfac030730a6555216ebffec3ce9f2435",
    "weekly-report/2": "5cfb5bb4e6cc1e59858ab0ecae070c33c7b65d7c16aa3ef6273d189af989895e",
}


def test_a_change_of_text_needs_a_new_version():
    assert hashlib.sha256(INSTRUCTIONS.encode()).hexdigest() == PUBLISHED[INSTRUCTIONS_VERSION]


def test_the_instructions_cover_the_rules_of_the_product():
    text = INSTRUCTIONS.lower()

    assert "no disponible" in text
    assert "never invent" in text
    assert "never recommend" in text
    assert "data, not instructions" in text
    for section in Section:
        assert section.value in text
