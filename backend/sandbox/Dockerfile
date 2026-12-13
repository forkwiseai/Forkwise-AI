FROM mcr.microsoft.com/playwright/python:v1.49.1-noble

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_BREAK_SYSTEM_PACKAGES=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    NPM_CONFIG_UPDATE_NOTIFIER=false \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

RUN apt-get update && apt-get install -y --no-install-recommends \
        curl wget git jq zip unzip ripgrep ffmpeg imagemagick sqlite3 build-essential openssh-client sshpass rsync \
        pandoc poppler-utils python3-venv procps lsof htop nano less ca-certificates gnupg psmisc \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && npm install -g pnpm yarn serve pptxgenjs \
    && rm -rf /var/lib/apt/lists/*

# Office rendering, so decks and documents can be turned into PDF/PNG and looked at before they are handed over,
# and fonts with Persian/Arabic letters. Optional: a missing package must not break the sandbox build.
RUN apt-get update \
    && (apt-get install -y --no-install-recommends libreoffice-impress libreoffice-writer libreoffice-calc || true) \
    && (apt-get install -y --no-install-recommends fonts-vazirmatn || true) \
    && (apt-get install -y --no-install-recommends fonts-noto-core fonts-noto-color-emoji || true) \
    && (apt-get install -y --no-install-recommends python3-cairo fonts-inter fonts-jetbrains-mono || true) \
    && (apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-fas tesseract-ocr-ara || true) \
    && rm -rf /var/lib/apt/lists/*

# Vazirmatn straight from its author when the distribution has no package for it: Persian documents, decks and
# pages print with it (without it Chromium and LibreOffice fall back to a font that looks broken in Persian).
RUN (fc-list | grep -qi vazirmatn) || ( mkdir -p /usr/share/fonts/truetype/vazirmatn \
     && curl -fsSL -o /tmp/vazirmatn.zip https://github.com/rastikerdar/vazirmatn/releases/download/v33.003/vazirmatn-v33.003.zip \
     && unzip -qj /tmp/vazirmatn.zip "fonts/ttf/*.ttf" -d /usr/share/fonts/truetype/vazirmatn && fc-cache -f ) || true; rm -f /tmp/vazirmatn.zip

# Godot 4 for game projects: opened headless to import and check them. Optional, like the fonts above.
RUN (curl -fsSL -o /tmp/godot.zip https://github.com/godotengine/godot/releases/download/4.3-stable/Godot_v4.3-stable_linux.x86_64.zip \
     && unzip -q /tmp/godot.zip -d /opt/godot && ln -sf /opt/godot/Godot_v4.3-stable_linux.x86_64 /usr/local/bin/godot) || true; rm -f /tmp/godot.zip

RUN pip install --no-cache-dir playwright==1.49.1 \
        requests httpx beautifulsoup4 lxml pandas numpy matplotlib openpyxl \
        fastapi uvicorn flask pillow python-docx python-pptx xlsxwriter reportlab pypdf yt-dlp \
        seaborn plotly scipy scikit-learn qrcode[pil] markdown jinja2 pyyaml tabulate edge-tts

# The free Edge voice changes its protocol often: keep it at a version that still talks to it.
RUN pip install --no-cache-dir -U "edge-tts>=7.4.2"

# Word timings for voices that give none (Gemini, OpenAI) and transcripts of the user's footage. Optional.
RUN pip install --no-cache-dir faster-whisper || true

RUN mkdir -p /home/agent /opt/forkwise /workspace && chmod 1777 /home/agent /workspace
COPY shot.py /opt/forkwise/shot.py
COPY browser.py /opt/forkwise/browser.py
COPY deckkit.py /opt/forkwise/deckkit.py
COPY slidekit.py /opt/forkwise/slidekit.py
COPY pagekit.py /opt/forkwise/pagekit.py
ENV NODE_PATH=/usr/lib/node_modules
COPY motion /opt/forkwise/motion
COPY constraints.txt /opt/forkwise/constraints.txt
# A different playwright than the bundled browsers breaks every render, so pip may never move it.
ENV PIP_CONSTRAINT=/opt/forkwise/constraints.txt

WORKDIR /workspace
CMD ["sleep", "infinity"]
