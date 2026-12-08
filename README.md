# ModelLab — 大语言模型评测与实验数据管理系统

## 目录说明
- `sql/`：成员 A 存放建表与初始化脚本（`init.sql`）
- `app/config.py`：读取 `.env` 数据库配置
- `app/db.py`：SQL Server 数据库连接与常用查询封装
- `app/services/`：成员 B 编写后端业务逻辑（登录鉴权、题库/Prompt 版本、实验与运行）
- `app/ui/`：成员 C 编写 Streamlit 页面与图表看板
- `test_db.py`：测试数据库连接

## 快速启动

### 1. 启动本地 SQL Server（可选，若连远程库可跳过）
```bash
docker compose up -d
```

### 2. 配置数据库连接
复制 `.env.example` 为 `.env`，按实际情况填写 `DB_HOST`、`DB_USER`、`DB_PASSWORD`、`DB_NAME`。

### 3. 创建虚拟环境并安装依赖
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 4. 测试数据库连接
```bash
python test_db.py
```
