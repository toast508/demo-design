# 导入配置解析库
import ast
import configparser
# 导入路径操作库
import os

# 项目根目录（base 的上一级）
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 从项目根目录 .env 加载环境变量（文件不存在时忽略）
try:
    from dotenv import load_dotenv
    # .env 优先于系统环境变量，方便本地轮换 Key
    load_dotenv(os.path.join(PROJECT_ROOT, ".env"), override=True)
except ImportError:
    pass


class Config:
    # 初始化配置，默认加载项目根目录下的 config.ini
    def __init__(self, config_file=None):
        if config_file is None:
            config_file = os.path.join(PROJECT_ROOT, "config.ini")
        # 创建配置解析器
        self.config = configparser.ConfigParser()
        # 读取配置文件
        self.config.read(config_file, encoding='utf-8')  # windows包gbk错误，增加encoding=utf-8

        # MySQL 配置
        # MySQL 主机地址
        # 获取section 是mysql host变量失败返回localhost
        self.MYSQL_HOST = self.config.get('mysql', 'host', fallback='localhost')

        # MySQL 用户名
        self.MYSQL_USER = self.config.get('mysql', 'user', fallback='root')
        # MySQL 密码（环境变量优先）
        self.MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD") or self.config.get('mysql', 'password', fallback='')
        # MySQL 数据库名
        self.MYSQL_DATABASE = self.config.get('mysql', 'database', fallback='subjects_kg')
        # 新增：MySQL 端口，默认3307
        self.MYSQL_PORT = self.config.getint('mysql', 'port', fallback=3307)
        
        # Redis 配置
        # Redis 主机地址
        self.REDIS_HOST = self.config.get('redis', 'host', fallback='localhost')
        # Redis 端口
        self.REDIS_PORT = self.config.getint('redis', 'port', fallback=6379)
        # Redis 密码
        self.REDIS_PASSWORD = self.config.get('redis', 'password', fallback='')
        # Redis 数据库编号
        self.REDIS_DB = self.config.getint('redis', 'db', fallback=0)

        # Milvus 配置
        # Milvus 主机地址
        self.MILVUS_HOST = self.config.get('milvus', 'host', fallback='localhost')
        # Milvus 端口
        self.MILVUS_PORT = self.config.get('milvus', 'port', fallback='19530')
        # Milvus 数据库名
        self.MILVUS_DATABASE_NAME = self.config.get('milvus', 'database_name', fallback='course')
        # Milvus 集合名
        self.MILVUS_COLLECTION_NAME = self.config.get('milvus', 'collection_name', fallback='courserag_0421')

        # LLM 配置
        # LLM 模型名
        self.LLM_MODEL = self.config.get('llm', 'model', fallback='qwen-plus')
        # DashScope / LLM API 密钥（环境变量优先）
        self.DASHSCOPE_API_KEY = (
            os.getenv("DASHSCOPE_API_KEY")
            or self.config.get('llm', 'dashscope_api_key', fallback='')
        )
        # DashScope API 地址
        self.DASHSCOPE_BASE_URL = self.config.get('llm', 'dashscope_base_url',
                                                  fallback='https://dashscope.aliyuncs.com/compatible-mode/v1')

        # 检索参数
        # 父块大小
        self.PARENT_CHUNK_SIZE = self.config.getint('retrieval', 'parent_chunk_size', fallback=1200)
        # 子块大小
        self.CHILD_CHUNK_SIZE = self.config.getint('retrieval', 'child_chunk_size', fallback=300)
        # 块重叠大小
        self.CHUNK_OVERLAP = self.config.getint('retrieval', 'chunk_overlap', fallback=50)
        # 检索返回数量
        self.RETRIEVAL_K = self.config.getint('retrieval', 'retrieval_k', fallback=5)
        # 最终候选数量
        self.CANDIDATE_M = self.config.getint('retrieval', 'candidate_m', fallback=2)

        # 应用配置
        # 有效来源列表
        self.VALID_SOURCES = ast.literal_eval(
            self.config.get('app', 'valid_sources', fallback='["ai", "java", "test", "ops", "bigdata"]'))
        # 客服电话
        self.CUSTOMER_SERVICE_PHONE = self.config.get('app', 'customer_service_phone', fallback='12345678')
        # 日志文件路径（相对路径按项目根目录解析）
        log_file = self.config.get('logger', 'log_file', fallback='logs/app.log')
        self.LOG_FILE = log_file if os.path.isabs(log_file) else os.path.join(PROJECT_ROOT, log_file)

        # 本地模型路径（由 scripts/download_models.py 下载）
        self.nlp_bert_doc_seg = os.path.join(
            PROJECT_ROOT, "rag_qa", "models", "nlp_bert_document-segmentation_chinese-base")
        self.bert_intent_cls = os.path.join(
            PROJECT_ROOT, "rag_qa", "core", "bert_query_classifier")


if __name__ == '__main__':
    conf = Config()
    print(conf.MYSQL_HOST)
