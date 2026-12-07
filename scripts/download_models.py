#!/usr/bin/env python
"""下载 KnowCourseQA 运行所需的公开模型。

用法：
    python scripts/download_models.py
    python scripts/download_models.py --mirror https://hf-mirror.com
    python scripts/download_models.py --only BAAI/bge-m3

模型会下载到 rag_qa/models/ 下（该目录已被 .gitignore 忽略）。
意图分类模型不在这里下载，使用 scripts/train_intent.py 训练。
"""
import argparse
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (repo_id, 本地目录, 额外忽略的权重格式)
MODELS = [
    # bge-m3 仓库只有 pytorch_model.bin，不能忽略 *.bin
    ("BAAI/bge-m3", os.path.join("rag_qa", "models", "bge-m3"), []),
    # 以下两个仓库同时有 .bin 和 .safetensors，只保留 safetensors
    ("BAAI/bge-reranker-large", os.path.join("rag_qa", "models", "bge-reranker-large"),
     ["*.bin", "*.h5", "*.msgpack"]),
    ("google-bert/bert-base-chinese", os.path.join("rag_qa", "models", "bert-base-chinese"),
     ["*.bin", "*.h5", "*.msgpack"]),
]

# 跳过图片、README、onnx 等运行时不需要的文件
IGNORE_PATTERNS = [
    ".DS_Store", "**/.DS_Store",
    "imgs/*", "*.jpg", "*.png", "*.webp", "*.gif",
    "*.md", "onnx/*",
]


def main():
    parser = argparse.ArgumentParser(description="Download models for KnowCourseQA")
    parser.add_argument("--mirror", default=None,
                        help="Hugging Face 镜像，例如 https://hf-mirror.com")
    parser.add_argument("--only", action="append", choices=[m[0] for m in MODELS],
                        help="只下载指定模型，可重复使用")
    args = parser.parse_args()

    if args.mirror:
        os.environ["HF_ENDPOINT"] = args.mirror
    # 国内网络下 Xet 传输经常超时，这里强制走普通 HTTP
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        sys.exit("缺少 huggingface_hub，请先执行：pip install -U huggingface_hub")

    selected = [m for m in MODELS if not args.only or m[0] in args.only]
    print("HF_ENDPOINT =", os.getenv("HF_ENDPOINT", "(default)"))

    for repo_id, rel_dir, extra_ignore in selected:
        target = os.path.join(PROJECT_ROOT, rel_dir)
        os.makedirs(target, exist_ok=True)
        print(f"\n==> {repo_id} -> {target}")
        snapshot_download(
            repo_id=repo_id,
            local_dir=target,
            ignore_patterns=IGNORE_PATTERNS + extra_ignore,
        )

    print("\n模型下载完成。")
    print("下一步：python scripts/train_intent.py（训练意图分类模型）")


if __name__ == "__main__":
    main()
