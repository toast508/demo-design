#!/usr/bin/env python
"""把课程文档切块并写入 Milvus。

目录约定：<source>_data，例如 ai_data、java_data。
文档的 source 字段会取目录名去掉 "_data" 后的部分。

用法：
    python scripts/ingest.py
    python scripts/ingest.py --dir rag_qa/data/ai_data
"""
import argparse
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from base import Config
from rag_qa.core.document_processor import process_documents
from rag_qa.core.vector_store import VectorStore


def main():
    parser = argparse.ArgumentParser(description="Ingest course documents into Milvus")
    parser.add_argument(
        "--dir",
        default=os.path.join(PROJECT_ROOT, "rag_qa", "data", "ai_data"),
        help="文档目录，默认 rag_qa/data/ai_data",
    )
    args = parser.parse_args()

    directory = args.dir
    if not os.path.isabs(directory):
        directory = os.path.join(PROJECT_ROOT, directory)
    if not os.path.isdir(directory):
        sys.exit(f"目录不存在：{directory}")

    conf = Config()
    print(f"文档目录: {directory}")
    print("正在加载模型并连接 Milvus ...")
    vector_store = VectorStore()

    chunks = process_documents(
        directory,
        conf.PARENT_CHUNK_SIZE,
        conf.CHILD_CHUNK_SIZE,
        conf.CHUNK_OVERLAP,
    )
    if not chunks:
        sys.exit("没有生成任何文档块，请检查目录和文件格式。")

    print(f"切块完成：{len(chunks)} 个子块，开始写入 Milvus ...")
    vector_store.add_documents(chunks)

    stats = vector_store.client.get_collection_stats(vector_store.collection_name)
    print(f"写入完成，集合 {vector_store.collection_name} 当前统计: {stats}")


if __name__ == "__main__":
    main()
