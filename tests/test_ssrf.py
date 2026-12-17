import pytest

from app.security.ssrf import UnsafeUrlError, assert_safe_url


def test_blocks_loopback():
    with pytest.raises(UnsafeUrlError):
        assert_safe_url("http://127.0.0.1/admin")


def test_blocks_localhost_name():
    with pytest.raises(UnsafeUrlError):
        assert_safe_url("http://localhost:8080/")


def test_blocks_cloud_metadata_ip():
    with pytest.raises(UnsafeUrlError):
        assert_safe_url("http://169.254.169.254/latest/meta-data/")


def test_blocks_non_http_scheme():
    with pytest.raises(UnsafeUrlError):
        assert_safe_url("file:///etc/passwd")


def test_blocks_private_range():
    with pytest.raises(UnsafeUrlError):
        assert_safe_url("http://10.0.0.5/")
