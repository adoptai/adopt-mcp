# A clean machine for testing the client install of the Adopt MCP.
# It holds what the install page asks a client to have, and nothing else:
# Python 3.11+, git and pipx. No Adopt code, no configuration, no login.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir pipx

RUN useradd --create-home client
USER client
WORKDIR /home/client
# What `pipx ensurepath` does on a client's machine.
ENV PATH="/home/client/.local/bin:${PATH}"

CMD ["sleep", "infinity"]
