import unittest
from unittest.mock import Mock
from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError
from drive_storage.drive_recovery import classify_error, read_with_recovery


class DriveRecoveryTests(unittest.TestCase):
    def test_transient_recovers(self):
        read = Mock(side_effect=[TimeoutError(), ConnectionError(), {"projects": []}])
        sleep = Mock()
        self.assertEqual(read_with_recovery(read, sleep=sleep), {"projects": []})
        self.assertEqual(read.call_count, 3)
        self.assertEqual([c.args for c in sleep.call_args_list], [(1,), (2,)])

    def test_integrity_failure_not_retried(self):
        for exc in (PermissionError("signature"), ValueError("bad data"), RefreshError("invalid_grant")):
            read, sleep = Mock(side_effect=exc), Mock()
            with self.assertRaises(type(exc)):
                read_with_recovery(read, sleep=sleep)
            read.assert_called_once()
            sleep.assert_not_called()

    def test_retry_exhausted(self):
        read, sleep = Mock(side_effect=TimeoutError()), Mock()
        with self.assertRaises(TimeoutError):
            read_with_recovery(read, sleep=sleep)
        self.assertEqual(read.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_http_classification(self):
        for status, retry in ((401, True), (403, False), (404, False), (429, True), (503, True)):
            response = Mock(status=status, reason="test")
            exc = HttpError(response, b"{}")
            self.assertEqual(classify_error(exc), (f"drive_http_{status}", retry))
