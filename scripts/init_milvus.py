#!/usr/bin/env python
"""创建 Milvus 数据库（默认 course）。

全新 Milvus 只有 default 数据库，而本项目配置使用 course。
集合由 rag_qa.core.vector_store.VectorStore 首次启动时自动创建。
"""
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from pymilvus import MilvusClient

from base import Config


def main():
    conf = Config()
    uri = f"http://{conf.MILVUS_HOST}:{conf.MILVUS_PORT}"
    client = MilvusClient(uri=uri, timeout=10)

    databases = client.list_databases()
    print("现有数据库:", databases)
    if conf.MILVUS_DATABASE_NAME not in databases:
        client.create_database(conf.MILVUS_DATABASE_NAME)
        print(f"已创建数据库: {conf.MILVUS_DATABASE_NAME}")
    else:
        print(f"数据库已存在: {conf.MILVUS_DATABASE_NAME}")

    db_client = MilvusClient(uri=uri, db_name=conf.MILVUS_DATABASE_NAME, timeout=10)
    print("集合:", db_client.list_collections())


if __name__ == "__main__":
    main()
