# AI Notes Generator 项目说明

## 项目简介
本项目旨在自动生成高质量的 LaTeX 讲义笔记。用户只需上传讲座的 PDF 课件（视觉材料）和音频/视频文件（语音材料），系统即可输出结构化、带图片的 LaTeX 文档。

---

## 主要功能
- 支持上传 PDF 讲义和音频/视频文件
- 自动提取 PDF 中的文本和图片
- 自动进行音频转写（支持音频和视频）
- 智能整合内容，生成结构化 LaTeX 讲义
- 图片自动插入到合适位置，带英文说明
- 支持流式输出，便于大文档处理

---

## 核心流程
1. **前端上传材料**：用户在网页上传 PDF 和音频/视频文件，填写讲座标题、语言、模板等信息。
2. **后端处理请求**：Flask 后端接收文件和表单信息，分为标准处理和流式处理两种路由。
3. **PDF 与音频处理**：
   - PDF：用 PyMuPDF 提取每页文本和图片，图片保存到指定目录。
   - 音频/视频：用 ffmpeg 提取音频，Whisper 进行语音识别。
4. **构建大模型提示词**：将所有信息拼接成详细英文 prompt，包含格式要求、图片插入规范等。
5. **调用 Gemini 大模型**：用 Google Gemini API 生成 LaTeX 格式讲义内容。
6. **流式返回 LaTeX 文本**：生成的 LaTeX 文本通过 Flask Response 流式返回前端。

---

## 目录结构说明
```
ai-notes-generator/
├── main_v2_2.py           # 主后端逻辑
├── static/images/         # 存放提取的图片
├── templates/index.html   # 前端上传页面
├── llm.env                # API密钥等环境变量
├── requirement.txt        # 依赖库
├── README.md              # 项目说明
```

---

## 主要依赖
- Flask
- PyMuPDF (fitz)
- whisper
- ffmpeg-python
- google-generativeai
- python-dotenv

---

## 使用方法
1. 安装依赖：
   ```bash
   pip install -r requirement.txt
   ```
2. 配置环境变量（llm.env），填写 Gemini API Key。
3. 启动服务：
   ```bash
   python main_v2_2.py
   ```
4. 浏览器访问 `http://localhost:5002`，上传材料并生成讲义。

---

## 生成的 LaTeX 文档结构
- `\documentclass{article}` 开头
- 包含必要宏包
- 标题、作者、日期、目录
- Section 0: 上次作业答疑
- Section 1: 新知识点总结（itemize 列表）
- Section 2: 详细讲解（分主题、分小节、带公式、带图片）
- 图片以 `figure` 环境插入，带英文说明和标签

---

## 典型用户流程
1. 用户访问网页，上传 PDF 和音频/视频，填写信息，点击生成
2. 后端处理文件，提取文本、图片、音频转写
3. 构建大模型提示词，调用 Gemini 生成 LaTeX
4. 前端流式接收 LaTeX 文本，用户可下载或复制

---

如需详细技术说明或遇到问题，请查阅源代码或联系开发者。