# -*- coding: utf-8 -*-
from io import BytesIO
from queue import Queue
from unittest.mock import Mock, call

from obs.model import GetObjectHeader, ResponseWrapper
from obs.transfer import downloadOperation


def make_download(path, size, client, notifier):
    metadata = client.getObjectMetadata.return_value
    metadata.status = 200
    metadata.body.contentLength = size
    metadata.body.lastModified = 'today'
    metadata.body.crc64 = None
    return downloadOperation('bucket', 'key', str(path), 3, 1, False, None,
                             GetObjectHeader(), None, None, client, notifier=notifier)


def test_download_releases_each_part_without_ending_shared_progress(tmp_path):
    client = Mock()
    notifier = Mock()
    connections = [Mock(spec=['close']), Mock(spec=['close'])]
    pool = Queue()

    def get_part(headers, notifier=None, **kwargs):
        index = {'0-2': 0, '3-5': 1}[headers.range]
        result = Mock(status=206)
        result.getheader.return_value = 'keep-alive'
        result.read = BytesIO([b'abc', b'def'][index]).read
        response = Mock(status=206)
        response.body.response = ResponseWrapper(
            connections[index], result, {'connSet': pool}, 3, notifier)
        return response

    client.getObject.side_effect = get_part
    path = tmp_path / 'object'
    operation = make_download(path, 6, client, notifier)
    operation._download()

    assert path.read_bytes() == b'abcdef'
    assert pool.get_nowait() is connections[0]
    assert pool.get_nowait() is connections[1]
    assert pool.empty()
    assert notifier.send.call_args_list == [call(0), call(3), call(3)]
    notifier.end.assert_not_called()


def test_download_discards_connection_on_incomplete_read(tmp_path):
    client = Mock()
    notifier = Mock()
    connection = Mock(spec=['close'])
    result = Mock(status=206)
    result.getheader.return_value = 'keep-alive'
    result.read.side_effect = [b'a', IOError('interrupted')]
    pool = Queue()

    def get_part(notifier=None, **kwargs):
        response = Mock(status=206)
        response.body.response = ResponseWrapper(connection, result, {'connSet': pool}, 3, notifier)
        return response

    client.getObject.side_effect = get_part
    operation = make_download(tmp_path / 'object', 3, client, notifier)
    operation._prepare()
    part = operation._record['downloadParts'][0]
    operation._download_part(part)

    assert not part['isCompleted']
    connection.close.assert_called_once_with()
    assert pool.empty()
    notifier.end.assert_not_called()
