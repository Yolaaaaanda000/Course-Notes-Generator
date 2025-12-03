#!/bin/bash

# AI Notes Generator 项目启动脚本
# 双击此文件即可在终端中启动项目

echo "🚀 启动 AI Notes Generator 项目..."

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# 切换到项目目录
cd "$SCRIPT_DIR"

echo "📁 当前目录: $(pwd)"

# 检查Python环境
if ! command -v python3 &> /dev/null; then
    echo "❌ 错误: 未找到 Python3，请先安装 Python3"
    echo "按任意键退出..."
    read -n 1
    exit 1
fi

echo "✅ Python3 已安装: $(python3 --version)"

# 检查虚拟环境
if [ ! -d "venv" ]; then
    echo "📦 创建虚拟环境..."
    python3 -m venv venv
fi

# 激活虚拟环境
echo "🔧 激活虚拟环境..."
source venv/bin/activate

# 安装依赖
echo "📚 安装项目依赖..."
pip install -r requirement.txt

# 检查环境变量文件
if [ ! -f "llm.env" ]; then
    echo "⚠️  警告: 未找到 llm.env 文件，请确保已配置 API 密钥"
fi

# 启动Flask应用
echo "🌐 启动 Flask 应用..."
echo "📍 应用将在 http://localhost:5002 运行"
echo "🛑 按 Ctrl+C 停止应用"
echo ""

python3 main.py

# 保持终端窗口打开
echo ""
echo "应用已停止，按任意键退出..."
read -n 1

