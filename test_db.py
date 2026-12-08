"""
Day 1 验收脚本：测试 Python 能否成功连上 SQL Server。
运行方式（先激活虚拟环境）：
    python test_db.py
"""

from app.db import query_one

# 查询当前连接的数据库名和 SQL Server 版本号
row = query_one("SELECT DB_NAME() AS db_name, @@VERSION AS version")

print("数据库连接成功！")
print("当前数据库：", row["db_name"])
print("SQL Server 版本：", row["version"].splitlines()[0])
