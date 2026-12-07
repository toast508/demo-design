#!/usr/bin/env python
"""训练意图分类模型（通用知识 / 专业咨询）。

默认使用：
    底座：rag_qa/models/bert-base-chinese
    训练：rag_qa/classify_data/chatgpt_generate_200.jsonl
          rag_qa/classify_data/training_data_1000.json
    验证：rag_qa/classify_data/chatgpt_generate_200_query.jsonl
    输出：rag_qa/core/bert_query_classifier

用法：
    python scripts/train_intent.py
    python scripts/train_intent.py --epochs 5 --batch-size 8
"""
import argparse
import json
import os
import sys
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

import numpy as np
import torch
from datasets import Dataset
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    Trainer,
    TrainingArguments,
)

LABELS = {"通用知识": 0, "专业咨询": 1}


def load_rows(path):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            query = item.get("query") or item.get("question")
            label = item.get("label")
            if not query or label not in LABELS:
                raise ValueError(f"无效样本（需要 query/question + label）：{item}")
            rows.append({"query": query, "label": LABELS[label]})
    return rows


def main():
    parser = argparse.ArgumentParser(description="Train BERT intent classifier")
    parser.add_argument(
        "--train", nargs="+",
        default=[
            os.path.join(PROJECT_ROOT, "rag_qa", "classify_data", "chatgpt_generate_200.jsonl"),
            os.path.join(PROJECT_ROOT, "rag_qa", "classify_data", "training_data_1000.json"),
        ],
        help="训练数据文件（JSON/JSONL，字段 query/question + label）",
    )
    parser.add_argument(
        "--eval",
        default=os.path.join(PROJECT_ROOT, "rag_qa", "classify_data", "chatgpt_generate_200_query.jsonl"),
        help="验证数据文件",
    )
    parser.add_argument(
        "--base-model",
        default=os.path.join(PROJECT_ROOT, "rag_qa", "models", "bert-base-chinese"),
        help="底座模型目录或 Hugging Face 模型名",
    )
    parser.add_argument(
        "--output",
        default=os.path.join(PROJECT_ROOT, "rag_qa", "core", "bert_query_classifier"),
        help="最终模型输出目录",
    )
    parser.add_argument("--work-dir", default=os.path.join(PROJECT_ROOT, "rag_qa", "core", "train_tmp"))
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=2e-5)
    parser.add_argument("--max-length", type=int, default=128)
    args = parser.parse_args()

    if not os.path.isdir(args.base_model) and "/" not in args.base_model:
        sys.exit(
            f"底座模型不存在：{args.base_model}\n"
            "请先执行：python scripts/download_models.py"
        )
    for path in list(args.train) + [args.eval]:
        if not os.path.exists(path):
            sys.exit(f"数据文件不存在：{path}")

    train_rows = sum((load_rows(p) for p in args.train), [])
    eval_rows = load_rows(args.eval)
    print(f"训练样本: {len(train_rows)}，验证样本: {len(eval_rows)}")

    tokenizer = AutoTokenizer.from_pretrained(args.base_model)
    model = AutoModelForSequenceClassification.from_pretrained(
        args.base_model,
        num_labels=len(LABELS),
        id2label={v: k for k, v in LABELS.items()},
        label2id=LABELS,
    )

    def preprocess(batch):
        enc = tokenizer(batch["query"], truncation=True, max_length=args.max_length)
        enc["labels"] = batch["label"]
        return enc

    keep = {"input_ids", "attention_mask", "token_type_ids", "labels"}

    def make_dataset(rows):
        ds = Dataset.from_list(rows).map(preprocess, batched=True)
        return ds.remove_columns([c for c in ds.column_names if c not in keep])

    train_ds = make_dataset(train_rows)
    eval_ds = make_dataset(eval_rows)
    collator = DataCollatorWithPadding(tokenizer=tokenizer)

    def compute_metrics(eval_pred):
        logits, labels = eval_pred
        preds = np.argmax(logits, axis=-1)
        return {"accuracy": float((preds == labels).mean())}

    os.makedirs(args.work_dir, exist_ok=True)
    os.makedirs(args.output, exist_ok=True)

    training_args = TrainingArguments(
        output_dir=args.work_dir,
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size * 2,
        learning_rate=args.lr,
        weight_decay=0.01,
        eval_strategy="epoch",
        save_strategy="no",
        logging_steps=20,
        report_to="none",
        fp16=torch.cuda.is_available(),
        seed=42,
        dataloader_num_workers=0,
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        data_collator=collator,
        compute_metrics=compute_metrics,
    )

    start = time.time()
    trainer.train()
    print(f"训练耗时: {time.time() - start:.1f}s")
    print("验证结果:", trainer.evaluate())

    model.save_pretrained(args.output)
    tokenizer.save_pretrained(args.output)
    with open(os.path.join(args.output, "label_map.json"), "w", encoding="utf-8") as f:
        json.dump(LABELS, f, ensure_ascii=False)
    print(f"模型已保存到: {args.output}")


if __name__ == "__main__":
    main()
