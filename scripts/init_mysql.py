#!/usr/bin/env python
"""初始化 MySQL 数据库/表，并导入 FAQ CSV。

CSV 需要包含以下列（支持中英文列名）：
    subject_name / 学科名称
    question     / 问题
    answer       / 答案

用法：
    python scripts/init_mysql.py --csv path/to/qa.csv
    python scripts/init_mysql.py --csv path/to/qa.csv --truncate
"""
import argparse
import csv
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

import pymysql

from base import Config

FIELD_ALIASES = {
    "subject_name": ("subject_name", "学科名称", "学科"),
    "question": ("question", "问题"),
    "answer": ("answer", "答案"),
}


def pick(fieldnames, aliases):
    for name in aliases:
        if name in fieldnames:
            return name
    return None


def main():
    parser = argparse.ArgumentParser(description="Initialize MySQL FAQ table")
    parser.add_argument("--csv", required=True, help="FAQ CSV 文件路径")
    parser.add_argument("--table", default="jpkb", help="表名，默认 jpkb")
    parser.add_argument("--truncate", action="store_true", help="导入前清空表")
    args = parser.parse_args()

    if not os.path.exists(args.csv):
        sys.exit(f"CSV 不存在：{args.csv}")

    conf = Config()
    db = conf.MYSQL_DATABASE
    table = args.table

    # 先不指定 database，确保数据库存在
    conn = pymysql.connect(
        host=conf.MYSQL_HOST,
        user=conf.MYSQL_USER,
        password=conf.MYSQL_PASSWORD,
        port=conf.MYSQL_PORT,
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db}` "
                "DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        conn.select_db(db)

        with conn.cursor() as cur:
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS `{table}` (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    subject_name VARCHAR(50),
                    question VARCHAR(1000),
                    answer LONGTEXT
                ) DEFAULT CHARACTER SET utf8mb4
            """)
            if args.truncate:
                cur.execute(f"TRUNCATE TABLE `{table}`")

        with open(args.csv, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            col_subject = pick(fieldnames, FIELD_ALIASES["subject_name"])
            col_question = pick(fieldnames, FIELD_ALIASES["question"])
            col_answer = pick(fieldnames, FIELD_ALIASES["answer"])
            if not col_question or not col_answer:
                sys.exit(
                    f"CSV 缺少问题/答案列。当前列：{fieldnames}\n"
                    "需要 subject_name/question/answer 或 学科名称/问题/答案"
                )
            rows = [
                (
                    row.get(col_subject, "") if col_subject else "",
                    row.get(col_question, ""),
                    row.get(col_answer, ""),
                )
                for row in reader
                if row.get(col_question)
            ]

        with conn.cursor() as cur:
            cur.executemany(
                f"INSERT INTO `{table}` (subject_name, question, answer) VALUES (%s, %s, %s)",
                rows,
            )
            cur.execute(f"SELECT COUNT(*) FROM `{table}`")
            total = cur.fetchone()[0]

        print(f"导入完成：{len(rows)} 条 -> {db}.{table}，当前总数 {total}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
