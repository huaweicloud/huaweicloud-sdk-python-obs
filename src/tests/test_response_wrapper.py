# -*- coding: utf-8 -*-
from io import BytesIO

import pytest

from obs import util
from obs.model import ResponseWrapper


class Response(object):
    def __init__(self, data):
        self.body = BytesIO(data)

    def read(self, amt=None):
        return self.body.read(amt)


def stream(data, length, checksum=None):
    return ResponseWrapper(None, Response(data), None, contentLength=length, obs_crc64=checksum)


@pytest.mark.parametrize("args, kwargs", [((), {}), ((None,), {}), ((), {"amt": None})])
def test_read_all_reports_truncation_before_returning(args, kwargs):
    response = stream(b"abc", 4)
    with pytest.raises(Exception, match="expected:4; received:3"):
        response.read(*args, **kwargs)


def test_final_unbounded_read_checks_crc_for_the_whole_body():
    response = stream(b"abcd", 4, "1")
    assert response.read(2) == b"ab"
    with pytest.raises(Exception, match="Consistency check failed"):
        response.read()


def test_zero_length_read_is_not_eof():
    checksum = util.Crc64(0)
    checksum.update(b"abcd")
    response = stream(b"abcd", 4, str(checksum.crc))
    assert response.read(0) == b""
    assert response.read(2) == b"ab"
    assert response.read(amt=0) == b""
    assert response.read() == b"cd"
    assert response.read_count == 4
    assert response.read() == b""


def test_bounded_read_still_checks_length_at_eof():
    response = stream(b"ab", 3)
    assert response.read(2) == b"ab"
    with pytest.raises(Exception, match="expected:3; received:2"):
        response.read(2)


def test_unknown_length_allows_read_to_end():
    assert stream(b"abc", None).read() == b"abc"
