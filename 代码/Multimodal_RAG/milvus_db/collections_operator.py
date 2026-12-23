from __future__ import annotations

from typing import Optional

from pymilvus import MilvusClient, DataType, Function, FunctionType

from utils.settings import require_milvus

COLLECTION_NAME = "t_doc_collection"
CONTEXT_COLLECTION_NAME = "t_context_collection"

_client: Optional[MilvusClient] = None


def get_milvus_client() -> MilvusClient:
    """Lazy singleton Milvus client from Settings (Plan D14)."""
    global _client
    if _client is None:
        s = require_milvus()
        kwargs = {
            "uri": s.milvus_uri,
            "user": s.milvus_user,
            "password": s.milvus_password,
        }
        if s.milvus_db_name:
            kwargs["db_name"] = s.milvus_db_name
        _client = MilvusClient(**kwargs)
    return _client


def reset_milvus_client() -> None:
    """Test helper: drop cached client."""
    global _client
    _client = None


def create_db_collection():
    client = get_milvus_client()
    schema = client.create_schema()
    schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True, auto_id=True)
    schema.add_field(
        field_name="text",
        datatype=DataType.VARCHAR,
        max_length=6000,
        enable_analyzer=True,
        analyzer_params={"tokenizer": "jieba", "filter": ["cnalphanumonly"]},
    )
    schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=1000, nullable=True)
    schema.add_field(field_name="filename", datatype=DataType.VARCHAR, max_length=1000, nullable=True)
    schema.add_field(field_name="filetype", datatype=DataType.VARCHAR, max_length=1000, nullable=True)
    schema.add_field(field_name="image_path", datatype=DataType.VARCHAR, max_length=1000, nullable=True)
    schema.add_field(field_name="title", datatype=DataType.VARCHAR, max_length=1000, nullable=True)
    schema.add_field(field_name="sparse", datatype=DataType.SPARSE_FLOAT_VECTOR)
    schema.add_field(field_name="dense", datatype=DataType.FLOAT_VECTOR, dim=1024)

    bm25_function = Function(
        name="text_bm25_emb",
        input_field_names=["text"],
        output_field_names=["sparse"],
        function_type=FunctionType.BM25,
    )
    schema.add_function(bm25_function)
    index_params = client.prepare_index_params()

    index_params.add_index(
        field_name="sparse",
        index_name="sparse_inverted_index",
        index_type="SPARSE_INVERTED_INDEX",
        metric_type="BM25",
        params={
            "inverted_index_algo": "DAAT_MAXSCORE",
            "bm25_k1": 1.2,
            "bm25_b": 0.75,
        },
    )
    index_params.add_index(
        field_name="dense",
        index_name="dense_inverted_index",
        index_type="AUTOINDEX",
        metric_type="IP",
    )

    client.create_collection(
        collection_name=COLLECTION_NAME,
        schema=schema,
        index_params=index_params,
    )


def create_store_collection():
    client = get_milvus_client()
    schema = client.create_schema()
    schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True, auto_id=True)
    schema.add_field(
        field_name="context_text",
        datatype=DataType.VARCHAR,
        max_length=6000,
        enable_analyzer=True,
        analyzer_params={"tokenizer": "jieba", "filter": ["cnalphanumonly"]},
    )
    schema.add_field(field_name="user", datatype=DataType.VARCHAR, max_length=1000, nullable=True)
    schema.add_field(field_name="timestamp", datatype=DataType.INT64, nullable=True)
    schema.add_field(field_name="message_type", datatype=DataType.VARCHAR, max_length=100, nullable=True)
    schema.add_field(field_name="context_sparse", datatype=DataType.SPARSE_FLOAT_VECTOR)
    schema.add_field(field_name="context_dense", datatype=DataType.FLOAT_VECTOR, dim=1024)

    bm25_function = Function(
        name="text_bm25_emb",
        input_field_names=["context_text"],
        output_field_names=["context_sparse"],
        function_type=FunctionType.BM25,
    )
    schema.add_function(bm25_function)
    index_params = client.prepare_index_params()

    index_params.add_index(
        field_name="context_sparse",
        index_name="context_sparse_inverted_index",
        index_type="SPARSE_INVERTED_INDEX",
        metric_type="BM25",
        params={
            "inverted_index_algo": "DAAT_MAXSCORE",
            "bm25_k1": 1.2,
            "bm25_b": 0.75,
        },
    )
    index_params.add_index(
        field_name="context_dense",
        index_name="context_dense_inverted_index",
        index_type="AUTOINDEX",
        metric_type="IP",
    )

    client.create_collection(
        collection_name=CONTEXT_COLLECTION_NAME,
        schema=schema,
        index_params=index_params,
    )


if __name__ == "__main__":
    create_store_collection()
    res = get_milvus_client().describe_collection(collection_name=COLLECTION_NAME)
    print(res)
