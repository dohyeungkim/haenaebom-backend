# Cloud Run GPU(NVIDIA L4)용 Ollama. 모델을 이미지에 미리 넣어 콜드스타트 때 다운로드하지 않게 한다.
FROM ollama/ollama:0.40.19

ENV OLLAMA_HOST=0.0.0.0:8080 \
    OLLAMA_MODELS=/models \
    OLLAMA_KEEP_ALIVE=-1 \
    OLLAMA_NUM_PARALLEL=4 \
    OLLAMA_DEBUG=false

RUN ollama serve & sleep 5 && \
    ollama pull gemma4:e4b && \
    ollama pull gemma4:12b && \
    kill %1 || true

ENTRYPOINT ["ollama", "serve"]
