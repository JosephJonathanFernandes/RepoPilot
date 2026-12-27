# Setup

```bash
python -m venv venv
pip install -r requirements.txt
```
# Usage
```bash
$ uvicorn app.main:app --reload
INFO:     Uvicorn running on http://127.0.0.1:8000
```
# Testing
```console
$ pytest
===== 1 passed in 0.01s =====
```