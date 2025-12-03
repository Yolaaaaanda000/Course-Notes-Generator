import os
import tempfile
import fitz  # PyMuPDF
import whisper
import ffmpeg
import http.client
import json
from flask import Flask, request, render_template, Response
from dotenv import load_dotenv
from datetime import datetime

# 加载环境变量
load_dotenv('llm.env')
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
os.environ['https_proxy'] = "http://127.0.0.1:8118"
os.environ['http_proxy'] = "http://127.0.0.1:8118"
os.environ['all_proxy'] = "socks5://127.0.0.1:8119"

app = Flask(__name__)

# 添加 CORS 支持
@app.after_request
def after_request(response):
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
    response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
    return response

def extract_pdf_text_and_images(pdf_path, image_dir, lecture_title):
    doc = fitz.open(pdf_path)
    all_text = []
    image_files = []
    for page_num, page in enumerate(doc):
        text = page.get_text()
        all_text.append(f"--- Page {page_num+1} ---\n{text}")
        for img_index, img in enumerate(page.get_images(full=True)):
            xref = img[0]
            pix = fitz.Pixmap(doc, xref)
            if pix.n < 5:  # this is GRAY or RGB
                # 讲座标题做前缀，去除空格和特殊字符
                safe_title = ''.join(c for c in lecture_title if c.isalnum() or c in ('_', '-'))
                img_path = os.path.join(image_dir, f"{safe_title}_page{page_num+1}_img{img_index+1}.png")
                pix.save(img_path)
                image_files.append(img_path)
            pix = None
    return "\n".join(all_text), image_files

def transcribe_audio(audio_path, model_size="base"):
    model = whisper.load_model(model_size)
    result = model.transcribe(audio_path)
    return result['text']

def extract_audio_from_video(video_path, output_audio_path):
    (
        ffmpeg
        .input(video_path)
        .output(output_audio_path, acodec='pcm_s16le', ac=1, ar='16k')
        .overwrite_output()
        .run(quiet=True)
    )
    return output_audio_path

def build_latex_prompt(pdf_text, asr_text, image_files, lecture_title, language, template):
    today = datetime.now().strftime("%Y-%m-%d")
    prompt = [
        "You are an expert academic assistant specializing in creating high-quality lecture notes in LaTeX format.",
        "Your task is to synthesize the information from the provided visual materials (lecture slides as PDF pages) and the audio transcript of the lecture.",
         "The instructor would first Answer questions from last homework, you should identify that part and isolate them from the new content.",
        "Please generate a complete, well-structured LaTeX document that strictly follows the format and instructions below.",
        
        "\n### Detailed Formatting Instructions ###\n",

        "\n1. **Overall Document Structure:**",
        "   - The output must be a single, complete LaTeX file, starting with `\\documentclass{article}` and ending with `\\end{document}`.",
        "   - Include necessary packages like `amsmath`, `amssymb`, `graphicx`, and `geometry`.",
        "   - Create a title block using `\\title`, `\\author`, `\\date`, and `\\maketitle`. The author is Palmdrive Academy and date is the day that you process this file.",
        "   - After `\\maketitle`, insert `\\tableofcontents` to generate a table of contents.",
       
        "\n2. **Section Zero: Questions from homework:**",

        "\n3. **Section One: New Key Concepts Summary:**",
        "   - Use the LaTeX command `\\section*{Knowledge Point Summary}` for the section heading (unnumbered).",
        "   - This section must contain a high-level, bulleted list (`\\itemize`) of all major definitions, formulas, and key ideas presented in the lecture.",

        "\n4. **Section Two: Detailed Lecture Walkthrough:**",
        "   - Use the LaTeX command `\\section*{Detailed Lecture Process}` as the main heading for this part (unnumbered).",
        "   - Following this heading, create numbered main topics using `\\section{[Topic Name]}` (e.g., `\\section{Linear Equations}`). These will be the core, numbered sections of the notes.",
        "   - Within each main topic, use sub-numbered sections `\\subsection{[Example or Sub-topic Name]}` for specific examples, practice problems, or conceptual breakdowns.",
        "   - For all worked-out examples and mathematical derivations, show all steps clearly. Use the `amsmath` `align*` environment for multi-line equations.",
        "   - there will be several sections of topics. you should list all the topics and their coresponding examples and exercises",
        "   - when processing the solutions of each question, you'd better write it down step by step, instead of transcribing all the words of the instructor",

        "\n5. **Critical Constraints:**",
        "   - **Strictly Adhere to Sources:** Do not add any information that is not present in the provided transcript or visual materials. All content must be directly verifiable from the sources.",
        r"   - Use \begin{itemize} ... \end{itemize} to wrap all \item commands. Never use \item outside of these environments.",

        "\n6.  **Handling ImagesDiagrams, Charts, and Tables:**:**",
        "For every diagram, chart, or table detected in the visual materials or audio materials (such as geometric figures, coordinate graphs, or tabular data)，",
        "For every image extracted from the PDF, you must insert it into the LaTeX document at the most appropriate place according to the context.（first paste the image and then start the illustration)  ",
        "Use the following LaTeX code format for each image:",
        r"\begin{figure}[H]",
        r"     \centering",
        r"     \includegraphics[width=0.8\textwidth]{images/<image_filename>}",
        r"     \caption{Please write a concise English caption describing the image content.}",
        r"     \label{fig:<image_filename_without_extension>}",
        r" \end{figure}",
        "The <image_filename> should be exactly as provided in the list below.  ",
        "Make sure to insert each image only once, and place it where it is most relevant to the surrounding content. ",
        "Remember to use \\usepackage{float} inorder to have the image at the right place.",

                 
        f"Lecture Title: {lecture_title}",
        f"Date: {today}",
        f"Output Language: {language}",
        f"Note Template: {template}",
        "",
        "## Visual Material (PDF) Extracted Text:",
        pdf_text if pdf_text else "(No visual material provided)",
        "",
        "## Audio/Video Transcript:",
        asr_text,
        "",
        "## Images extracted from PDF (describe and insert marks in LaTeX):",
    ]
    if image_files:
        for img_path in image_files:
            prompt.append(f"- {os.path.basename(img_path)}")
    return "\n".join(prompt)

def build_markdown_prompt(pdf_text, asr_text, image_files, lecture_title, language, template):
    today = datetime.now().strftime("%Y-%m-%d")
    prompt = [
        "You are an expert academic assistant specializing in creating high-quality lecture notes in Markdown format.",
        "Your task is to synthesize the information from the provided visual materials (lecture slides as PDF pages) and the audio transcript of the lecture.",
        "The instructor would first Answer questions from last homework, you should identify that part and isolate them from the new content.",
        "Please generate a complete, well-structured Markdown document that strictly follows the format and instructions below.",
        
        "\n### Detailed Formatting Instructions ###\n",

        "\n1. **Overall Document Structure:**",
        "   - The output must be a single, complete Markdown file.",
        "   - Start with a title using `# {Lecture Title}`.",
        "   - Include metadata: Author: Palmdrive Academy, Date: {today}.",
        "   - Add a table of contents using `- [Section Name](#section-name)` format.",
       
        "\n2. **Section Zero: Questions from homework:**",
        "   - Use `## Questions from Homework` as the section heading.",

        "\n3. **Section One: New Key Concepts Summary:**",
        "   - Use `## Knowledge Point Summary` for the section heading.",
        "   - This section must contain a high-level, bulleted list of all major definitions, formulas, and key ideas presented in the lecture.",
        "   - Use Markdown list syntax: `- Item` or `* Item`.",

        "\n4. **Section Two: Detailed Lecture Walkthrough:**",
        "   - Use `## Detailed Lecture Process` as the main heading for this part.",
        "   - Following this heading, create numbered main topics using `### [Topic Name]` (e.g., `### Linear Equations`).",
        "   - Within each main topic, use sub-sections `#### [Example or Sub-topic Name]` for specific examples, practice problems, or conceptual breakdowns.",
        "   - For all worked-out examples and mathematical derivations, show all steps clearly.",
        "   - Use code blocks with `$$` for LaTeX math equations (inline) or `$$$$` for block equations.",
        "   - There will be several sections of topics. You should list all the topics and their corresponding examples and exercises.",
        "   - When processing the solutions of each question, you'd better write it down step by step, instead of transcribing all the words of the instructor.",

        "\n5. **Critical Constraints:**",
        "   - **Strictly Adhere to Sources:** Do not add any information that is not present in the provided transcript or visual materials. All content must be directly verifiable from the sources.",
        "   - Use proper Markdown syntax for lists, headings, and formatting.",

        "\n6. **Handling Images, Diagrams, Charts, and Tables:**",
        "For every diagram, chart, or table detected in the visual materials or audio materials (such as geometric figures, coordinate graphs, or tabular data),",
        "For every image extracted from the PDF, you must insert it into the Markdown document at the most appropriate place according to the context (first paste the image and then start the illustration).",
        "Use the following Markdown code format for each image:",
        "```",
        "![Image Description](images/<image_filename>)",
        "*Caption: Please write a concise English caption describing the image content.*",
        "```",
        "The <image_filename> should be exactly as provided in the list below.",
        "Make sure to insert each image only once, and place it where it is most relevant to the surrounding content.",

                 
        f"Lecture Title: {lecture_title}",
        f"Date: {today}",
        f"Output Language: {language}",
        f"Note Template: {template}",
        "",
        "## Visual Material (PDF) Extracted Text:",
        pdf_text if pdf_text else "(No visual material provided)",
        "",
        "## Audio/Video Transcript:",
        asr_text,
        "",
        "## Images extracted from PDF (describe and insert marks in Markdown):",
    ]
    if image_files:
        for img_path in image_files:
            prompt.append(f"- {os.path.basename(img_path)}")
    else:
        prompt.append("(No images extracted)")
    return "\n".join(prompt)

def generate_latex_with_gemini(prompt):
    """
    使用 http.client 调用 Gemini API，支持流式输出
    """
    import sys
    print("[LOG] Step 1: 开始调用 API", file=sys.stderr, flush=True)
    
    conn = http.client.HTTPSConnection("api2.aigcbest.top")
    
    # 将 prompt 转换为字符串（如果是列表则连接）
    if isinstance(prompt, list):
        prompt_text = "\n".join(prompt)
    else:
        prompt_text = prompt
    
    print(f"[LOG] Step 2: Prompt 长度: {len(prompt_text)} 字符", file=sys.stderr, flush=True)
    
    payload = json.dumps({
        "model": "gemini-2.5-pro",
        "stream": True,  # 保持流式输出
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": prompt_text
                    }
                ]
            }
        ]
    })
    
    headers = {
        'Accept': 'application/json',
        'Authorization': f'Bearer {GEMINI_API_KEY}',
        'Content-Type': 'application/json'
    }
    
    print(f"[LOG] Step 3: 发送请求到 api2.aigcbest.top/v1/chat/completions", file=sys.stderr, flush=True)
    print(f"[LOG] Step 3.1: API Key 前缀: {GEMINI_API_KEY[:10]}...", file=sys.stderr, flush=True)
    
    try:
        conn.request("POST", "/v1/chat/completions", payload, headers)
        res = conn.getresponse()
        
        print(f"[LOG] Step 4: 收到响应，状态码: {res.status}", file=sys.stderr, flush=True)
        print(f"[LOG] Step 4.1: 响应头: {dict(res.getheaders())}", file=sys.stderr, flush=True)
        
        # 流式读取响应
        buffer = b""
        has_content = False
        chunk_count = 0
        line_count = 0
        content_chunks = 0
        
        print("[LOG] Step 5: 开始读取流式响应", file=sys.stderr, flush=True)
        
        while True:
            chunk = res.read(1024)
            chunk_count += 1
            
            if not chunk:
                print(f"[LOG] Step 6: 读取完成，共读取 {chunk_count} 个chunk", file=sys.stderr, flush=True)
                print(f"[LOG] Step 6.1: 剩余 buffer 长度: {len(buffer)} 字节", file=sys.stderr, flush=True)
                
                # 处理剩余的buffer
                if buffer:
                    print(f"[LOG] Step 6.2: 处理剩余 buffer", file=sys.stderr, flush=True)
                    lines = buffer.split(b'\n')
                    print(f"[LOG] Step 6.3: 剩余 buffer 分割为 {len(lines)} 行", file=sys.stderr, flush=True)
                    
                    for line in lines:
                        line = line.strip()
                        if not line or line == b'data: [DONE]':
                            if line == b'data: [DONE]':
                                print("[LOG] Step 6.4: 收到 [DONE] 标记", file=sys.stderr, flush=True)
                            continue
                        if line.startswith(b'data: '):
                            try:
                                data_str = line[6:].decode('utf-8')
                                print(f"[LOG] Step 6.5: 解析数据行: {data_str[:100]}...", file=sys.stderr, flush=True)
                                data = json.loads(data_str)
                                if 'choices' in data and len(data['choices']) > 0:
                                    delta = data['choices'][0].get('delta', {})
                                    content = delta.get('content', '')
                                    print(f"[LOG] Step 6.6: 提取到内容: '{content[:50]}...' (长度: {len(content)})", file=sys.stderr, flush=True)
                                    if content:
                                        has_content = True
                                        content_chunks += 1
                                        class Chunk:
                                            def __init__(self, text):
                                                self.text = text
                                        yield Chunk(content)
                                else:
                                    print(f"[LOG] Step 6.7: choices 为空或不存在，数据: {data_str[:200]}", file=sys.stderr, flush=True)
                            except (json.JSONDecodeError, KeyError) as e:
                                print(f"[LOG] Step 6.8: 解析错误: {type(e).__name__}: {str(e)}", file=sys.stderr, flush=True)
                                print(f"[LOG] Step 6.9: 问题数据: {line[:200]}", file=sys.stderr, flush=True)
                                continue
                break
            
            buffer += chunk
            line_count += 1
            
            # 处理 SSE (Server-Sent Events) 格式的流式响应
            lines = buffer.split(b'\n')
            buffer = lines[-1]  # 保留最后一个不完整的行
            
            if line_count % 10 == 0:
                print(f"[LOG] Step 5.{line_count}: 已处理 {line_count} 个chunk, buffer中有 {len(lines)} 行", file=sys.stderr, flush=True)
            
            for line in lines[:-1]:
                line = line.strip()
                if not line or line == b'data: [DONE]':
                    if line == b'data: [DONE]':
                        print("[LOG] Step 5.x: 收到 [DONE] 标记", file=sys.stderr, flush=True)
                    continue
                if line.startswith(b'data: '):
                    try:
                        data_str = line[6:].decode('utf-8')
                        data = json.loads(data_str)
                        # 提取内容
                        if 'choices' in data and len(data['choices']) > 0:
                            delta = data['choices'][0].get('delta', {})
                            content = delta.get('content', '')
                            if content:
                                has_content = True
                                content_chunks += 1
                                if content_chunks <= 3 or content_chunks % 10 == 0:
                                    print(f"[LOG] Step 5.y: 提取到内容块 #{content_chunks}: '{content[:50]}...'", file=sys.stderr, flush=True)
                                # 创建一个简单的对象来模拟原来的 chunk.text 属性
                                class Chunk:
                                    def __init__(self, text):
                                        self.text = text
                                yield Chunk(content)
                        else:
                            print(f"[LOG] Step 5.z: choices 为空或不存在，数据: {data_str[:200]}", file=sys.stderr, flush=True)
                    except (json.JSONDecodeError, KeyError) as e:
                        print(f"[LOG] Step 5.error: 解析错误: {type(e).__name__}: {str(e)}", file=sys.stderr, flush=True)
                        print(f"[LOG] Step 5.error.data: 问题数据: {line[:200]}", file=sys.stderr, flush=True)
                        continue
        
        print(f"[LOG] Step 7: 流式读取完成，has_content={has_content}, content_chunks={content_chunks}", file=sys.stderr, flush=True)
        
        # 如果没有收到任何内容，返回错误信息
        if not has_content:
            print("[LOG] Step 8: 警告 - 没有收到任何内容！", file=sys.stderr, flush=True)
            class ErrorChunk:
                def __init__(self, error_msg):
                    self.text = error_msg
            yield ErrorChunk("Error: No content received from API. Please check the response format.")
        
        conn.close()
        print("[LOG] Step 9: 连接已关闭", file=sys.stderr, flush=True)
    except Exception as e:
        print(f"[LOG] ERROR: 异常发生: {type(e).__name__}: {str(e)}", file=sys.stderr, flush=True)
        import traceback
        print(f"[LOG] ERROR traceback: {traceback.format_exc()}", file=sys.stderr, flush=True)
        # 错误处理：返回错误信息
        class ErrorChunk:
            def __init__(self, error_msg):
                self.text = f"Error: {error_msg}"
        yield ErrorChunk(str(e))

def process_lecture_materials(visual_file, audio_file, lecture_title, language, template, output_format, image_dir):
    """
    处理讲座材料的核心逻辑
    visual_file: 可选的PDF文件
    audio_file: 必需的音频/视频文件
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        # 处理PDF文件（可选）
        pdf_text = ""
        image_files = []
        if visual_file and visual_file.filename:
            pdf_path = os.path.join(tmpdir, visual_file.filename)
            visual_file.save(pdf_path)
            os.makedirs(image_dir, exist_ok=True)
            pdf_text, image_files = extract_pdf_text_and_images(pdf_path, image_dir, lecture_title)

        # 处理音频/视频文件（必需）
        audio_ext = os.path.splitext(audio_file.filename)[1].lower()
        if audio_ext in ['.mp3', '.wav', '.m4a']:
            audio_path = os.path.join(tmpdir, audio_file.filename)
            audio_file.save(audio_path)
        elif audio_ext in ['.mp4', '.mov', '.avi']:
            video_path = os.path.join(tmpdir, audio_file.filename)
            audio_file.save(video_path)
            audio_path = os.path.join(tmpdir, "extracted_audio.wav")
            extract_audio_from_video(video_path, audio_path)
        elif audio_ext in ['.txt', '.md', '.docx']:
            # 文本文件直接读取
            text_path = os.path.join(tmpdir, audio_file.filename)
            audio_file.save(text_path)
            with open(text_path, 'r', encoding='utf-8') as f:
                asr_text = f.read()
            # 根据格式生成提示词
            if output_format == 'latex':
                prompt = build_latex_prompt(pdf_text, asr_text, image_files, lecture_title, language, template)
            else:
                prompt = build_markdown_prompt(pdf_text, asr_text, image_files, lecture_title, language, template)
            return prompt, None, 200
        else:
            return None, "Unsupported audio/video format", 400

        # 语音识别和生成提示词
        asr_text = transcribe_audio(audio_path)
        if output_format == 'latex':
            prompt = build_latex_prompt(pdf_text, asr_text, image_files, lecture_title, language, template)
        else:
            prompt = build_markdown_prompt(pdf_text, asr_text, image_files, lecture_title, language, template)

        return prompt, None, 200

def generate_content_response(prompt, output_format):
    """
    生成内容的通用函数，流式输出，支持LaTeX和Markdown格式
    """
    import sys
    def stream_content():
        try:
            print(f"[LOG] generate_content_response: 开始处理，格式: {output_format}", file=sys.stderr, flush=True)
            found_start = False
            buffer = ""
            chunk_count = 0
            total_yielded = 0
            
            for chunk in generate_latex_with_gemini(prompt):
                # 兼容 Gemini API chunk 可能为空的情况
                text = getattr(chunk, "text", None)
                if not text:
                    print(f"[LOG] generate_content_response: chunk #{chunk_count} 没有 text 属性", file=sys.stderr, flush=True)
                    continue
                
                chunk_count += 1
                print(f"[LOG] generate_content_response: 收到 chunk #{chunk_count}, 文本长度: {len(text)}, 内容预览: {text[:50]}...", file=sys.stderr, flush=True)
                
                if not found_start:
                    buffer += text
                    print(f"[LOG] generate_content_response: buffer 累积长度: {len(buffer)}", file=sys.stderr, flush=True)
                    
                    if output_format == 'latex':
                        # LaTeX格式：查找documentclass开始
                        key = "\\documentclass{article}"
                        idx = buffer.find(key)
                        if idx != -1:
                            print(f"[LOG] generate_content_response: 找到 LaTeX 开始标记，位置: {idx}", file=sys.stderr, flush=True)
                            yield buffer[idx:]
                            total_yielded += len(buffer[idx:])
                            found_start = True
                            buffer = ""
                        elif len(buffer) > 500:
                            # 如果buffer太长还没找到开始标记，直接输出
                            print(f"[LOG] generate_content_response: buffer 超过 500 字符，直接输出", file=sys.stderr, flush=True)
                            yield buffer
                            total_yielded += len(buffer)
                            found_start = True
                            buffer = ""
                    else:
                        # Markdown格式：查找第一个#标题或直接开始
                        if buffer.strip().startswith('#') or len(buffer) > 100:
                            print(f"[LOG] generate_content_response: Markdown 格式，找到开始标记或长度足够", file=sys.stderr, flush=True)
                            yield buffer
                            total_yielded += len(buffer)
                        found_start = True
                        buffer = ""
                else:
                    print(f"[LOG] generate_content_response: 已找到开始，直接输出文本，长度: {len(text)}", file=sys.stderr, flush=True)
                    yield text
                    total_yielded += len(text)
            
            print(f"[LOG] generate_content_response: 循环结束，chunk_count={chunk_count}, total_yielded={total_yielded}", file=sys.stderr, flush=True)
            
            # 如果循环结束但还有buffer内容，输出它
            if buffer and not found_start:
                print(f"[LOG] generate_content_response: 输出剩余 buffer，长度: {len(buffer)}", file=sys.stderr, flush=True)
                yield buffer
                total_yielded += len(buffer)
            
            # 如果没有任何内容，输出错误信息
            if chunk_count == 0:
                print("[LOG] generate_content_response: 警告 - 没有收到任何 chunk！", file=sys.stderr, flush=True)
                yield "Error: No content received from API. Please check your API key and network connection."
            
            print(f"[LOG] generate_content_response: 完成，总共输出 {total_yielded} 字符", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"[LOG] generate_content_response ERROR: {type(e).__name__}: {str(e)}", file=sys.stderr, flush=True)
            import traceback
            print(f"[LOG] generate_content_response ERROR traceback: {traceback.format_exc()}", file=sys.stderr, flush=True)
            yield f"Error: {str(e)}"
    
    mimetype = 'text/plain' if output_format == 'latex' else 'text/markdown'
    return Response(stream_content(), mimetype=mimetype)

# 新增：合并路由处理逻辑

def handle_generate_request(image_dir):
    if request.method == 'POST':
        # 获取文件（visual_file是可选的）
        visual_file = request.files.get('visual_material')
        audio_file = request.files.get('audio_material')
        
        # 验证音频文件是必需的
        if not audio_file or not audio_file.filename:
            return "Audio/video file is required", 400
        
        lecture_title = request.form.get('title', 'Untitled Lecture')
        output_format = request.form.get('format', 'latex')
        language = request.form.get('language', 'English')
        template = request.form.get('template', 'Standard')

        prompt, error, status_code = process_lecture_materials(
            visual_file, audio_file, lecture_title, language, template, output_format, image_dir
        )
        if error:
            return error, status_code
        return generate_content_response(prompt, output_format)
    return render_template('index_streaming.html')

@app.route('/', methods=['GET', 'POST'])
def index():
    # 使用临时目录存储图片
    image_dir = os.path.join(tempfile.gettempdir(), "images")
    return handle_generate_request(image_dir)

@app.route('/generate_stream', methods=['POST', 'OPTIONS'])
def generate_stream():
    if request.method == 'OPTIONS':
        return '', 200
    # 使用静态目录存储图片
    image_dir = os.path.join(app.root_path, "static", "images")
    return handle_generate_request(image_dir)

if __name__ == '__main__':
    app.run(debug=True, port=5002) 