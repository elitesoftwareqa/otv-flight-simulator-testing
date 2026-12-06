# Builds the flight software and runs the C++ and Python tests on Ubuntu 24.04.
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake git libsqlite3-dev python3 python3-venv ca-certificates
WORKDIR /app
COPY python_tests/requirements.txt python_tests/requirements.txt
RUN python3 -m venv /venv && /venv/bin/pip install --no-cache-dir -r python_tests/requirements.txt \
    && /venv/bin/python -m playwright install --with-deps chromium
ENV PATH="/venv/bin:$PATH"
COPY . .
RUN cmake -S . -B build && cmake --build build -j"$(nproc)"
CMD ["sh", "-c", "ctest --test-dir build --output-on-failure && python -m pytest python_tests -q"]