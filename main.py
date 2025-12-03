import os
import tempfile
import fitz  # PyMuPDF
import whisper
import ffmpeg
import google.generativeai as genai
from flask import Flask, request, render_template, Response
from dotenv import load_dotenv
from datetime import datetime

# 加载环境变量
load_dotenv('llm.env')
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
os.environ['https_proxy'] = "http://127.0.0.1:8118"
os.environ['http_proxy'] = "http://127.0.0.1:8118"
os.environ['all_proxy'] = "socks5://127.0.0.1:8119"

app = Flask(__name__)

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

def build_prompt(pdf_text, asr_text, image_files, lecture_title, language, template):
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
        pdf_text,
        "",
        "## Audio/Video Transcript:",
        asr_text,
        "",
        "## Images extracted from PDF (describe and insert marks in LaTeX):",
    ]
    for img_path in image_files:
        prompt.append(f"- {os.path.basename(img_path)}")    
    return prompt

def generate_latex_with_gemini(prompt):
    model = genai.GenerativeModel('models/gemini-2.5-flash')
    response = model.generate_content(prompt, stream=True)
    for chunk in response:
        yield chunk

def process_lecture_materials(visual_file, audio_file, lecture_title, language, template, image_dir):
    """
    处理讲座材料的核心逻辑
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        # 处理PDF文件
        pdf_path = os.path.join(tmpdir, visual_file.filename)
        visual_file.save(pdf_path)
        os.makedirs(image_dir, exist_ok=True)
        pdf_text, image_files = extract_pdf_text_and_images(pdf_path, image_dir, lecture_title)

        # 处理音频/视频文件
        audio_ext = os.path.splitext(audio_file.filename)[1].lower()
        if audio_ext in ['.mp3', '.wav', '.m4a']:
            audio_path = os.path.join(tmpdir, audio_file.filename)
            audio_file.save(audio_path)
        elif audio_ext in ['.mp4', '.mov', '.avi']:
            video_path = os.path.join(tmpdir, audio_file.filename)
            audio_file.save(video_path)
            audio_path = os.path.join(tmpdir, "extracted_audio.wav")
            extract_audio_from_video(video_path, audio_path)
        else:
            return None, "Unsupported audio/video format", 400

        # 语音识别和生成提示词
        asr_text = transcribe_audio(audio_path)
        prompt = build_prompt(pdf_text, asr_text, image_files, lecture_title, language, template)

        return prompt, None, 200

def generate_latex_response(prompt):
    """
    生成LaTeX响应的通用函数，流式输出，并处理 Gemini API chunk 可能为空的问题
    """
    def stream_latex():
        try:
            found_start = False
            buffer = ""
            for chunk in generate_latex_with_gemini(prompt):
                # 兼容 Gemini API chunk 可能为空的情况
                text = getattr(chunk, "text", None)
                if not text:
                    continue
                if not found_start:
                    buffer += text
                    #【已修正】将查找的 key 从 r"\\documentclass{article}" 改为 "\\documentclass{article}"
                    # 这样才能正确匹配模型生成的、只含单个反斜杠的 LaTeX 命令
                    key = "\\documentclass{article}"
                    idx = buffer.find(key)
                    if idx != -1:
                        yield buffer[idx:]
                        found_start = True
                        buffer = ""
                else:
                    yield text
        except Exception as e:
            yield f"Error: {str(e)}"
    return Response(stream_latex(), mimetype='text/plain')

# 新增：合并路由处理逻辑

def handle_generate_request(image_dir):
    if request.method == 'POST':
        visual_file = request.files['visual_material']
        audio_file = request.files['audio_material']
        lecture_title = request.form.get('title', 'Untitled Lecture')
        language = request.form.get('language', 'English')
        template = request.form.get('template', 'Standard')

        prompt, error, status_code = process_lecture_materials(
            visual_file, audio_file, lecture_title, language, template, image_dir
        )
        if error:
            return error, status_code
        return generate_latex_response(prompt)
    return render_template('index.html')

@app.route('/', methods=['GET', 'POST'])
def index():
    # 使用临时目录存储图片
    image_dir = os.path.join(tempfile.gettempdir(), "images")
    return handle_generate_request(image_dir)

@app.route('/generate_stream', methods=['POST'])
def generate_stream():
    # 使用静态目录存储图片
    image_dir = os.path.join(app.root_path, "static", "images")
    return handle_generate_request(image_dir)

if __name__ == '__main__':
    app.run(debug=True, port=5002) 