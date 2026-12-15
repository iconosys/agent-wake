"""A closed ``WakeSignal`` never touches a descriptor number another file has since reused.

A notify after close once wrote ``1`` over byte 0 of a host's SQLite registry: the database's
connection had taken the freed writer number, and SQLite's ``pwrite`` I/O leaves the offset
at 0.
"""

import errno
import os

import pytest

from agent_wake.waiting import WakeSignal

pytestmark = pytest.mark.skipif(
    os.name == "nt", reason="the Windows signal is a socket pair, not a descriptor pair"
)

HEADER = b"SQLite format 3\x00"


def _reuse_numbers(signal, database):
    """Close ``signal``, then reopen its reader number on devnull and its writer on the file."""
    reader, writer = int(signal.reader), int(signal.writer)
    signal.close()
    placeholder = os.open(os.devnull, os.O_RDONLY)
    reused = os.open(database, os.O_RDWR)
    assert (placeholder, reused) == (reader, writer)
    return placeholder, reused


def test_given_a_closed_signal_whose_writer_number_a_file_reused_when_notified_then_the_file_is_untouched(
    tmp_path,
):
    database = tmp_path / "registry.sqlite3"
    database.write_bytes(HEADER + b"\x00" * 64)
    signal = WakeSignal()
    placeholder, reused = _reuse_numbers(signal, database)
    try:
        signal.notify()
    finally:
        os.close(reused)
        os.close(placeholder)

    assert database.read_bytes()[: len(HEADER)] == HEADER


def test_given_a_closed_signal_whose_numbers_were_reused_when_closed_again_then_the_reusers_stay_open(
    tmp_path,
):
    database = tmp_path / "registry.sqlite3"
    database.write_bytes(HEADER)
    signal = WakeSignal()
    placeholder, reused = _reuse_numbers(signal, database)
    try:
        signal.close()

        os.fstat(placeholder)
        os.fstat(reused)
    finally:
        os.close(reused)
        os.close(placeholder)


def test_given_a_closed_signal_whose_reader_number_was_reused_when_consumed_then_it_raises_bad_descriptor(
    tmp_path,
):
    database = tmp_path / "registry.sqlite3"
    database.write_bytes(HEADER)
    signal = WakeSignal()
    placeholder, reused = _reuse_numbers(signal, database)
    try:
        with pytest.raises(OSError) as raised:
            signal.consume()

        assert raised.value.errno == errno.EBADF
    finally:
        os.close(reused)
        os.close(placeholder)
