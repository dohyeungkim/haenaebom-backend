# Cloud Run CPU용 Ollama. 요청이 있을 때만 과금되고(요청 기반 과금), 쓰지 않으면 0대로 줄어든다.
# 모델은 이미지에 미리 넣어 콜드스타트 때 다운로드하지 않는다.
FROM ollama/ollama:0.40.19

ENV OLLAMA_HOST=0.0.0.0:8080 \
    OLLAMA_MODELS=/models \
    OLLAMA_KEEP_ALIVE=-1 \
    OLLAMA_NUM_PARALLEL=1 \
    OLLAMA_MAX_LOADED_MODELS=1

ARG MODELS="gemma4:e2b"
RUN ollama serve & sleep 5 && \
    for m in $MODELS; do ollama pull $m; done && \
    kill %1 || true

ENTRYPOINT ["ollama", "serve"]
