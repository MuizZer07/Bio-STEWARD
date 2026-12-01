# The image tools/host_tests_docker.sh runs the VS Code extension's host tests in: Node, Python, uv, and the libraries
# VS Code needs on Linux, with Xvfb as a virtual display so no window appears on the developer's screen.
FROM node:22-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends xvfb xauth python3 python3-venv python3-pip git rsync \
      libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libgtk-3-0 libgbm1 libasound2 libxss1 libxkbfile1 \
      libsecret-1-0 libxshmfence1 libxrandr2 libxcomposite1 libxdamage1 libxfixes3 libpango-1.0-0 libcairo2 \
 && rm -rf /var/lib/apt/lists/* \
 && pip3 install --break-system-packages uv
