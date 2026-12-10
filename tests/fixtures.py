# _*_ coding: utf-8 _*_

import os

import pytest
import pytest_asyncio
from fhirspec import Configuration
from pytest_docker_fixtures import IS_TRAVIS, images

from fhirpath.search.connectors import create_connection
from fhirpath.search.fhirspec import settings

from ._utils import (
    SERVICE_IMAGES,
    TestAsyncElasticsearchEngine,
    TestElasticsearchEngine,
    _cleanup_es,
    _init_fhirbase_structure,
    _load_es_data,
    _setup_es_index,
    pg_image,
)

__author__ = "Md Nazrul Islam<email2nazrul@gmail.com>"


images.configure(
    "elasticsearch",
    *SERVICE_IMAGES["elasticsearch"],
    env={
        "xpack.security.enabled": None,  # unset
        "discovery.type": "single-node",
        "http.host": "0.0.0.0",
        "transport.host": "127.0.0.1",
    },
)

images.configure(
    "postgresql",
    *SERVICE_IMAGES["postgresql"],
    # Test-only container: trust auth (postgres >= 13 images refuse to start without
    # a password or an explicit auth method).
    env={
        "POSTGRES_USER": "postgres",
        "POSTGRES_DB": "fhir_db",
        "POSTGRES_HOST_AUTH_METHOD": "trust",
    },
)


@pytest.fixture
def response():
    """Sample pytest fixture.

    See more at: http://doc.pytest.org/en/latest/fixture.html
    """
    # import requests
    # return requests.get('https://github.com/audreyr/cookiecutter-pypackage')


@pytest.fixture(scope="module")
def fhir_spec_settings():
    """ """
    config = Configuration.from_module(settings)

    yield config


@pytest.fixture(scope="session")
def fhirbase_pg():
    if os.environ.get("POSTGRESQL"):
        yield os.environ["POSTGRESQL"].split(":")
    else:
        if IS_TRAVIS:
            host = "localhost"
            port = 6379
        else:
            host, port = pg_image.run()

        yield host, port  # provide the fixture value

        if not IS_TRAVIS:
            pg_image.stop()


@pytest.fixture(scope="session")
def es_connection(es):
    """ """
    host, port = es
    conn_str = "es://@{0}:{1}/".format(host, port)
    conn = create_connection(conn_str, "elasticsearch.Elasticsearch")
    assert conn.raw_connection.ping()
    yield conn


@pytest_asyncio.fixture
async def async_es_connection(es):
    """ """
    host, port = es
    conn_str = "es://@{0}:{1}/".format(host, port)
    conn = create_connection(conn_str, "elasticsearch.AsyncElasticsearch")
    assert await conn.raw_connection.ping()
    yield conn
    await conn.raw_connection.close()


@pytest.fixture(scope="session")
def engine(es_connection):
    """ """
    engine = TestElasticsearchEngine(es_connection)
    yield engine


@pytest_asyncio.fixture
async def async_engine(async_es_connection):
    """ """
    engine = TestAsyncElasticsearchEngine(async_es_connection)
    yield engine


@pytest.fixture
def es_data(es_connection):
    """ """
    # do create index with other settings
    _setup_es_index(es_connection)
    _load_es_data(es_connection)

    # es connection, meta data of fixture, i.e id
    yield es_connection, None
    # clean up
    _cleanup_es(es_connection.raw_connection)


@pytest.fixture(scope="session")
def init_fhirbase_pg(fhirbase_pg):
    """ """
    host, port = fhirbase_pg
    conn_str = "postgresql://postgres@{0}:{1}/fhir_db".format(host, port)
    connection = create_connection(conn_str)
    _init_fhirbase_structure(connection)
    yield connection


# https://github.com/PyO3/pyo3
# https://github.com/Stranger6667/jsonschema-rs/tree/master/python


# --- PostgreSQL search backend (spec 002) ------------------------------------------


@pytest.fixture(scope="session")
def pg_url(fhirbase_pg):
    host, port = fhirbase_pg
    return "postgresql://postgres@{0}:{1}/fhir_db".format(host, port)


@pytest.fixture(scope="session")
def pg_connection(init_fhirbase_pg):
    """fhirbase schema + search setup + IPA fixtures, derived rows backfilled.

    Session scoped and read-only for tests: tests that write must use their own
    resource ids and remove them (or use tables outside ``PG_SEARCH_TYPES``).
    """
    from fhirpath.enums import FHIR_VERSION
    from fhirpath.search.engine.postgresql import backfill, setup

    from ._utils import PG_SEARCH_TYPES, load_ipa_pg_data

    connection = init_fhirbase_pg
    setup(connection, FHIR_VERSION.R4, resource_types=PG_SEARCH_TYPES)
    # data is inserted with the triggers live; backfill is then a no-op check
    load_ipa_pg_data(connection)
    backfill(connection, PG_SEARCH_TYPES)
    yield connection


@pytest.fixture(scope="session")
def pg_engine(pg_connection):
    from fhirpath.search.engine.postgresql import PostgresSearchConfig

    from ._utils import PG_SEARCH_TYPES, _pg_engine_classes

    engine_class, _ = _pg_engine_classes()
    return engine_class(
        FHIR_VERSION_R4(),
        lambda engine: pg_connection,
        None,
        PostgresSearchConfig(resource_types=PG_SEARCH_TYPES),
    )


@pytest_asyncio.fixture
async def async_pg_connection(pg_connection, pg_url):
    from fhirpath.search.connectors.factory.postgresql import create_async

    connection = create_async(pg_url)
    yield connection
    await connection.close()


@pytest_asyncio.fixture
async def async_pg_engine(async_pg_connection):
    from fhirpath.search.engine.postgresql import PostgresSearchConfig

    from ._utils import PG_SEARCH_TYPES, _pg_engine_classes

    _, engine_class = _pg_engine_classes()
    return engine_class(
        FHIR_VERSION_R4(),
        lambda engine: async_pg_connection,
        None,
        PostgresSearchConfig(resource_types=PG_SEARCH_TYPES),
    )


def FHIR_VERSION_R4():
    from fhirpath.enums import FHIR_VERSION

    return FHIR_VERSION.R4


@pytest.fixture(scope="session")
def es_parity_engine(es_connection):
    """ES engine over the same IPA data as ``pg_engine`` (parity tests)."""
    from ._utils import ES_PARITY_INDEX, load_ipa_es_data

    engine = load_ipa_es_data(es_connection)
    yield engine
    # other ES fixtures may already have removed every index
    es_connection.raw_connection.indices.delete(
        index=ES_PARITY_INDEX, ignore_unavailable=True
    )
