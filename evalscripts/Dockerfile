FROM python:3.11-slim

ENV PIP_NO_CACHE_DIR=1 \
    PYTHONUNBUFFERED=1 \
    NLTK_DATA=/usr/share/nltk_data \
    PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple

WORKDIR /opt/workbench

# Debian 源换成清华镜像加速 apt；git 用于安装 git 依赖，libsndfile1 是 soundfile（音频类 benchmark）的运行库，build-essential 用于源码构建 Polygon3，curl/unzip 用于下载 NLTK 资源
RUN sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g; s|security.debian.org|mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends git libsndfile1 build-essential curl unzip \
    && rm -rf /var/lib/apt/lists/*

# GitHub 加速前缀，网络可达时用 --build-arg GITHUB_PROXY= 置空直连
ARG GITHUB_PROXY=https://gh-proxy.com/
# git 依赖浅克隆到固定目录：pip 的 partial clone（逐 blob 请求）经代理极慢，浅克隆一次性打包传输；
# 本层放在平台源码 COPY 之前，修改平台代码不会让克隆缓存失效
RUN git clone --depth 1 "${GITHUB_PROXY}https://github.com/sierra-research/tau-bench" /opt/gitdeps/tau-bench \
    && git clone --depth 1 --branch v0.2.0 "${GITHUB_PROXY}https://github.com/sierra-research/tau2-bench" /opt/gitdeps/tau2-bench \
    && git clone --depth 1 "${GITHUB_PROXY}https://github.com/claw-eval/claw-eval.git" /opt/gitdeps/claw-eval \
    && git -C /opt/gitdeps/claw-eval fetch --depth 1 origin d3f02d4938ab0832377d90535013def2b1a2fdc0 \
    && git -C /opt/gitdeps/claw-eval checkout --detach FETCH_HEAD

COPY evalscope/ ./evalscope/
COPY evalscripts/pyproject.toml ./evalscripts/pyproject.toml
COPY evalscripts/src/ ./evalscripts/src/

# 依赖清单与 Makefile 的 evalscripts-venv 保持一致（镜像里额外包含 ocr_bench extra 的 Polygon3）；
# git 依赖单独一条 pip 命令安装：tau2 要求 tenacity>=9 与 google-genai 的 <9 冲突，
# 整体解析会失败，分开安装时 pip 只对已装包告警，与本机 venv 的安装方式一致
# 部分依赖会把 numpy 压到 1.x，pyarrow>=17 需要 numpy 2，因此钉在兼容 numpy 1.x 的版本
RUN pip install --upgrade pip \
    && pip install './evalscope[sandbox,ifeval,ifbench,multi_if,arena_hard,openai_mrcr,ocr_bench,cc_ocr_v2,omnidoc_bench,olmocr_bench,maritime_ocr_bench,miniwob,olympiad_bench,air_bench,caption,swe_bench,torgo,toolathlon,bfcl,wide_search]' \
        seqeval soundfile 'pandas' 'pyarrow<17' editdistance jieba \
        './evalscripts' \
    && pip install '/opt/gitdeps/tau-bench' '/opt/gitdeps/tau2-bench' 'claw-eval[sandbox,mock,web] @ file:///opt/gitdeps/claw-eval' \
    && rm -rf /opt/gitdeps \
    && git config --system url."${GITHUB_PROXY}https://github.com/".insteadOf "https://github.com/"

# evalscope 的 NLTK 资源里 averaged_perceptron_tagger_eng 只有 GitHub raw 一个源，直连不可达；
# 构建期把三个资源直接下载到 NLTK_DATA=/usr/share/nltk_data，运行期任何用户都能命中，check 只做本地验证
RUN mkdir -p /usr/share/nltk_data/tokenizers /usr/share/nltk_data/corpora /usr/share/nltk_data/taggers \
    && curl -fsSL "https://modelscope-open.oss-cn-hangzhou.aliyuncs.com/open_data/nltk_data/punkt_tab.zip" -o /tmp/punkt_tab.zip \
    && unzip -q /tmp/punkt_tab.zip -d /usr/share/nltk_data/tokenizers \
    && curl -fsSL "https://gitee.com/yzy0612/nltk_data/raw/gh-pages/packages/corpora/stopwords.zip" -o /tmp/stopwords.zip \
    && unzip -q /tmp/stopwords.zip -d /usr/share/nltk_data/corpora \
    && curl -fsSL "${GITHUB_PROXY}https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/taggers/averaged_perceptron_tagger_eng.zip" -o /tmp/averaged_perceptron_tagger_eng.zip \
    && unzip -q /tmp/averaged_perceptron_tagger_eng.zip -d /usr/share/nltk_data/taggers \
    && rm -f /tmp/punkt_tab.zip /tmp/stopwords.zip /tmp/averaged_perceptron_tagger_eng.zip \
    && python -c "from evalscope.utils.resource_utils import check_nltk_data; check_nltk_data('punkt_tab'); check_nltk_data('stopwords'); check_nltk_data('averaged_perceptron_tagger_eng')"

RUN useradd --create-home runner && mkdir -p /work && chown runner:runner /work
USER runner
WORKDIR /work

CMD ["dataset-import-runner"]
