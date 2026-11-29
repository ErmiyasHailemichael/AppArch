import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app import main


class FakeRedis:
    """In-test stand-in that records values and TTLs."""

    def __init__(self):
        self.values, self.ttls = {}, {}

    async def get(self, key):
        return self.values.get(key)

    async def set(self, key, value, ex=None):
        self.values[key], self.ttls[key] = value, ex

    async def aclose(self):
        pass


class DownRedis(FakeRedis):
    async def get(self, key):
        raise RedisConnectionError("down")

    async def set(self, key, value, ex=None):
        raise RedisConnectionError("down")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "SLOW_QUERY_SECONDS", 0)
    with TestClient(main.app) as c:
        main.app.state.redis = FakeRedis()
        yield c


def test_first_request_is_a_miss(client):
    r = client.get("/api/data/1")
    assert r.status_code == 200
    assert r.headers["X-Cache"] == "MISS"


def test_second_request_is_a_hit(client):
    first = client.get("/api/data/1")
    second = client.get("/api/data/1")
    assert second.headers["X-Cache"] == "HIT"
    assert second.json() == first.json()


def test_value_is_stored_with_ttl(client):
    client.get("/api/data/7")
    assert main.app.state.redis.ttls["data:7"] == 60


def test_redis_down_still_serves_data(client):
    main.app.state.redis = DownRedis()
    r = client.get("/api/data/1")
    assert r.status_code == 200
    assert r.headers["X-Cache"] == "BYPASS"
    assert r.json()["id"] == 1


def test_health_and_compute(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/compute").status_code == 200
