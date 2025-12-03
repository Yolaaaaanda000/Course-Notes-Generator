document.addEventListener('DOMContentLoaded', function() {
    const generateBtn = document.getElementById('generate-btn');
    const loader = document.getElementById('loader');
    const statusText = document.getElementById('status-text');
    const outputSection = document.getElementById('output-section');
    const latexSource = document.getElementById('latex-source');
    const latexPreview = document.getElementById('latex-preview');
    const downloadTexBtn = document.getElementById('download-tex-btn');

    generateBtn.addEventListener('click', async () => {
        const visualFile = document.getElementById('visual-material').files[0];
        const audioFile = document.getElementById('audio-material').files[0];
        const lectureTitle = document.getElementById('lecture-title').value;
        const outputLanguage = document.getElementById('output-language').value;
        const noteTemplate = document.getElementById('note-template').value;

        if (!visualFile || !audioFile) {
            alert('Please upload both a visual and an audio/transcript file.');
            return;
        }

        const formData = new FormData();
        formData.append('visual_material', visualFile);
        formData.append('audio_material', audioFile);
        formData.append('title', lectureTitle);
        formData.append('language', outputLanguage);
        formData.append('template', noteTemplate);

        loader.classList.remove('hidden');
        statusText.textContent = 'Streaming... This may take a moment.';
        outputSection.classList.add('hidden');
        generateBtn.disabled = true;

        try {
            const response = await fetch('/generate_stream', {
                method: 'POST',
                body: formData
            });

            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            let latex = '';
            let firstChunk = true;
            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                const chunk = decoder.decode(value);
                latex += chunk;
                latexSource.value = latex;
                // 实时预览
                const match = latex.match(/\\begin{document}([\\s\\S]*?)\\end{document}/);
                let previewContent = latex;
                if (match) previewContent = match[1];
                latexPreview.innerHTML = previewContent;
                if (firstChunk) {
                    outputSection.classList.remove('hidden');
                    firstChunk = false;
                }
                MathJax.typesetPromise([latexPreview]);
            }
            statusText.textContent = 'Generation complete!';
        } catch (error) {
            console.error('Error:', error);
            statusText.textContent = `An error occurred: ${error.message}`;
        } finally {
            loader.classList.add('hidden');
            generateBtn.disabled = false;
        }
    });

    downloadTexBtn.addEventListener('click', () => {
        const texContent = latexSource.value;
        if (!texContent) return;

        const blob = new Blob([texContent], { type: 'text/plain;charset=utf-8' });
        const url = URL.createObjectURL(blob);

        const a = document.createElement('a');
        a.href = url;
        const lectureTitle = document.getElementById('lecture-title').value || "notes";
        a.download = `${lectureTitle.replace(/ /g, '_')}.tex`;

        document.body.appendChild(a);
        a.click();

        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    });
}); 