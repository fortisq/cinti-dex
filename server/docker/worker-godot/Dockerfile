FROM cinti-dex/harness-worker:linux
RUN apt-get update && apt-get install -y --no-install-recommends \
    libfontconfig1 libfreetype6 libx11-6 libx11-xcb1 libxcursor1 libxinerama1 \
    libxi6 libxrandr2 libgl1 libasound2 libpulse0 libudev1 libnss3 \
    libxkbcommon0 libxkbcommon-x11-0 libdbus-1-3 libxext6 libxrender1 \
    libxcb1 libxau6 libxdmcp6 \
    && rm -rf /var/lib/apt/lists/*
COPY Godot_v4.7.2-stable_linux.x86_64 /opt/godot/godot
COPY linux_release.x86_64 /root/.local/share/godot/export_templates/4.7.2.stable/linux_release.x86_64
RUN chmod +x /opt/godot/godot
ENV DEX_GODOT_EDITOR=/opt/godot/godot
WORKDIR /workspace
ENTRYPOINT ["python", "/workspace/server/harness_worker.py"]