from unittest.mock import Mock

import pytest

from transport.podman import _get_podman_disk_available_bytes


@pytest.mark.parametrize(("store", "expected"), [
    ({"graphRootAllocated": 100, "graphRootUsed": 55}, 45),
    ({"graphRootAllocated": 100, "graphRootUsed": 100}, 0),
    ({"graphRootAllocated": 100, "graphRootUsed": 101}, None),
    ({"graphRootAllocated": 100, "graphRootUsed": -1}, None),
    ({"graphRootAllocated": 100, "graphRootUsed": "55"}, None),
    ({"graphRootAllocated": 100, "graphRootUsed": True}, None),
    ({}, None),
])
def test_capacity_uses_podman_server_bytes_and_caches(store, expected):
    podman = Mock()
    podman.system_info.return_value = {"store": store}
    assert _get_podman_disk_available_bytes(podman) == expected
    assert _get_podman_disk_available_bytes(podman) == expected
    podman.system_info.assert_called_once_with(timeout=1)


def test_unreachable_podman_has_no_disk_reading():
    podman = Mock()
    podman.system_info.side_effect = TimeoutError
    assert _get_podman_disk_available_bytes(podman) is None
