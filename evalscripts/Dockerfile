FROM python:3.11-slim

ENV PIP_NO_CACHE_DIR=1 \
    PYTHONUNBUFFERED=1 \
    NLTK_DATA=/usr/share/nltk_data

WORKDIR /opt/workbench
COPY evalscope/ ./evalscope/
COPY evalscripts/pyproject.toml ./evalscripts/pyproject.toml
COPY evalscripts/src/ ./evalscripts/src/

RUN pip install --upgrade pip \
    && pip install './evalscope[sandbox,ifeval,ifbench,multi_if,arena_hard,openai_mrcr]' seqeval './evalscripts' \
    && python -c "from evalscope.utils.resource_utils import check_nltk_data; check_nltk_data('punkt_tab'); check_nltk_data('stopwords'); check_nltk_data('averaged_perceptron_tagger_eng')"

RUN useradd --create-home runner && mkdir -p /work && chown runner:runner /work
USER runner
WORKDIR /work

CMD ["dataset-import-runner"]
