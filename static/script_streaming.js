document.addEventListener('DOMContentLoaded', function() {
    const generateBtn = document.getElementById('generate-btn');
    const loader = document.getElementById('loader');
    const statusText = document.getElementById('status-text');
    const outputSection = document.getElementById('output-section');
    const sourceContent = document.getElementById('source-content');
    const previewContent = document.getElementById('preview-content');
    const downloadBtn = document.getElementById('download-btn');

    generateBtn.addEventListener('click', async () => {
        const visualFile = document.getElementById('visual-material').files[0];
        const audioFile = document.getElementById('audio-material').files[0];
        const lectureTitle = document.getElementById('lecture-title').value;
        const outputFormat = document.getElementById('output-format').value;
        const outputLanguage = document.getElementById('output-language').value;
        const noteTemplate = document.getElementById('note-template').value;

        // 音频/视频文件是必需的
        if (!audioFile) {
            alert('Please upload an audio/video or transcript file. This is required.');
            return;
        }

        const formData = new FormData();
        // PDF文件是可选的
        if (visualFile) {
            formData.append('visual_material', visualFile);
        }
        formData.append('audio_material', audioFile);
        formData.append('title', lectureTitle);
        formData.append('format', outputFormat);
        formData.append('language', outputLanguage);
        formData.append('template', noteTemplate);

        loader.classList.remove('hidden');
        statusText.textContent = 'Streaming... This may take a moment.';
        outputSection.classList.add('hidden');
        generateBtn.disabled = true;

        try {
            console.log('[LOG] 前端: 开始发送请求到 /generate_stream');
            const response = await fetch('/generate_stream', {
                method: 'POST',
                body: formData
            });

            console.log('[LOG] 前端: 收到响应，状态码:', response.status);
            
            if (!response.ok) {
                const errorText = await response.text();
                console.error('[LOG] 前端: 响应错误:', errorText);
                statusText.textContent = `Error: ${response.status} ${response.statusText}. ${errorText}`;
                loader.classList.add('hidden');
                generateBtn.disabled = false;
                return;
            }

            if (!response.body) {
                console.error('[LOG] 前端: 响应没有 body');
                statusText.textContent = 'Error: Response has no body';
                loader.classList.add('hidden');
                generateBtn.disabled = false;
                return;
            }

            console.log('[LOG] 前端: 开始读取流式响应');
            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            let content = '';
            let firstChunk = true;
            const outputFormat = document.getElementById('output-format').value;
            const sourceTitle = document.getElementById('source-title');
            const sourceContent = document.getElementById('source-content');
            const previewContent = document.getElementById('preview-content');
            
            // 根据格式更新标题
            if (outputFormat === 'latex') {
                sourceTitle.textContent = 'LaTeX Source Code (Editable)';
            } else {
                sourceTitle.textContent = 'Markdown Source Code (Editable)';
            }
            
            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                
                if (value) {
                    const chunk = decoder.decode(value, { stream: true });
                    if (chunk) {
                        content += chunk;
                        sourceContent.value = content;
                        
                        // 实时预览
                        let previewText = content;
                        if (outputFormat === 'latex') {
                            // LaTeX预览：提取document内容
                            const match = content.match(/\\begin{document}([\\s\\S]*?)\\end{document}/);
                            if (match) previewText = match[1];
                            previewContent.innerHTML = previewText;
                            MathJax.typesetPromise([previewContent]);
                        } else {
                            // Markdown预览：简单渲染
                            previewContent.innerHTML = content.replace(/\n/g, '<br>');
                        }
                        
                        if (firstChunk) {
                            outputSection.classList.remove('hidden');
                            firstChunk = false;
                        }
                    }
                }
            }
            
            // 确保显示输出区域，即使内容为空
            if (content.trim().length === 0) {
                statusText.textContent = 'Generation complete, but no content received. Please check the console for errors.';
                console.error('No content received from server');
            } else {
                statusText.textContent = 'Generation complete!';
            }
            
            // 确保输出区域显示
            if (firstChunk && content.trim().length > 0) {
                outputSection.classList.remove('hidden');
            }
        } catch (error) {
            console.error('[LOG] 前端: 捕获到错误:', error);
            console.error('[LOG] 前端: 错误类型:', error.constructor.name);
            console.error('[LOG] 前端: 错误消息:', error.message);
            console.error('[LOG] 前端: 错误堆栈:', error.stack);
            
            let errorMessage = `An error occurred: ${error.message}`;
            if (error.message === 'Failed to fetch') {
                errorMessage = 'Failed to fetch: 无法连接到服务器。请确保 Flask 应用正在运行在 http://localhost:5002';
            }
            statusText.textContent = errorMessage;
        } finally {
            loader.classList.add('hidden');
            generateBtn.disabled = false;
        }
    });

    downloadBtn.addEventListener('click', () => {
        const content = document.getElementById('source-content').value;
        if (!content) return;

        const outputFormat = document.getElementById('output-format').value;
        const lectureTitle = document.getElementById('lecture-title').value || "notes";
        const fileExtension = outputFormat === 'latex' ? '.tex' : '.md';
        const mimeType = outputFormat === 'latex' ? 'text/plain;charset=utf-8' : 'text/markdown;charset=utf-8';

        const blob = new Blob([content], { type: mimeType });
        const url = URL.createObjectURL(blob);

        const a = document.createElement('a');
        a.href = url;
        a.download = `${lectureTitle.replace(/ /g, '_')}${fileExtension}`;

        document.body.appendChild(a);
        a.click();

        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    });
}); 