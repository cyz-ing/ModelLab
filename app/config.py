"""
项目配置模块：负责从根目录的 .env 文件读取数据库连接信息。
类比 Java Spring Boot 的 application.yml / @Value 读取配置。
"""

import os
from dotenv import load_dotenv

# 加载项目根目录下的 .env 文件，把里面的 KEY=VALUE 放进环境变量里
load_dotenv()

# os.getenv("键名", "默认值")：读取环境变量，读不到就用后面的默认值
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "1433"))  # 环境变量读出来都是字符串，端口号转成 int
DB_USER = os.getenv("DB_USER", "sa")
DB_PASSWORD = os.getenv("DB_PASSWORD", "ModelLab123!")
DB_NAME = os.getenv("DB_NAME", "modellab_db")
