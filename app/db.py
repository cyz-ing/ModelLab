"""
数据库连接与常用 SQL 操作封装（使用 pymssql 驱动）。
类比 Java 里的 JDBC 工具类 / JdbcTemplate。

说明：pymssql 的参数占位符统一用 %s（不管是字符串还是数字都写 %s），
例如：query_one("SELECT * FROM users WHERE username = %s", ("admin_demo",))
"""

import pymssql
from app.config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME


def get_conn(database=None):
    """
    获取一个 SQL Server 数据库连接。
    参数 database 不传时，默认连接 .env 里配置的 DB_NAME（modellab_db）。
    """
    return pymssql.connect(
        server=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=database or DB_NAME,
        charset="UTF-8",  # 保证中文正常读写
    )


def query_all(sql, params=()):
    """
    执行 SELECT 查询，返回所有行。
    返回值是“字典列表”，例如：[{"user_id": 1, "username": "admin_demo"}, ...]
    """
    # with 语句类似 Java 的 try-with-resources，离开代码块后自动关闭连接
    with get_conn() as conn:
        # as_dict=True 让每行结果变成字典，直接用 row["字段名"] 取值，比 row[0] 更直观
        with conn.cursor(as_dict=True) as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()


def query_one(sql, params=()):
    """
    执行 SELECT 查询，只返回第一行（字典）；查不到时返回 None（类似 Java 的 null）。
    """
    with get_conn() as conn:
        with conn.cursor(as_dict=True) as cursor:
            cursor.execute(sql, params)
            return cursor.fetchone()


def execute(sql, params=()):
    """
    执行 INSERT / UPDATE / DELETE 语句，并提交事务。
    返回受影响的行数。
    """
    with get_conn() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql, params)
            conn.commit()  # 增删改必须 commit，数据才会真正落库
            return cursor.rowcount
