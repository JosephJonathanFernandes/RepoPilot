RepoPilot Validation Report
===========================

Status: **PASS**
Repositories evaluated: 8
False positives: 0
False negatives: 0

Scanner
-------
**fastapi_app**:
- Files: 7
- Directories: 4
- Source Files: 5

**go_app**:
- Files: 4
- Directories: 6
- Source Files: 3

**large_repo**:
- Files: 101
- Directories: 1
- Source Files: 101

**monorepo**:
- Files: 4
- Directories: 5
- Source Files: 0

**node_app**:
- Files: 6
- Directories: 4
- Source Files: 4

**python_cli**:
- Files: 4
- Directories: 1
- Source Files: 3

**react_app**:
- Files: 7
- Directories: 4
- Source Files: 5

**rust_cli**:
- Files: 2
- Directories: 1
- Source Files: 1

Facts
-----
**fastapi_app**:
- Languages Recall: 1/1
- Frameworks Recall: 1/1
- Important Files Recall: 1/1

**go_app**:
- Languages Recall: 1/1
- Manifests Recall: 1/1

**large_repo**:
- Languages Recall: 1/1

**monorepo**:
- Manifests Recall: 4/4

**node_app**:
- Languages Recall: 1/1
- Manifests Recall: 2/2
- Package Managers Recall: 1/1

**python_cli**:
- Languages Recall: 1/1
- Important Files Recall: 1/1

**react_app**:
- Languages Recall: 1/1
- Frameworks Recall: 1/1
- Manifests Recall: 1/1
- Package Managers Recall: 1/1

**rust_cli**:
- Languages Recall: 1/1
- Frameworks Recall: 1/1
- Manifests Recall: 1/1
- Package Managers Recall: 1/1

Entry Points
------------
**fastapi_app**:
- Entry Points Recall: 1/1

**go_app**:
- Entry Points Recall: 1/1

**large_repo**:
- Entry Points Recall: 1/1

**monorepo**:

**node_app**:
- Entry Points Recall: 1/1

**python_cli**:
- Entry Points Recall: 1/1

**react_app**:

**rust_cli**:
- Entry Points Recall: 1/1

Run Instructions
----------------
**fastapi_app**:
- Run Instructions Recall: 2/2
- Commands Found: ['pip install -r requirements.txt', 'python -m unittest discover', 'python -m venv venv', 'python app/main.py', 'uvicorn app.main:app --reload']

**go_app**:
- Run Instructions Recall: 1/1
- Commands Found: ['go mod download', 'go run ./cmd/server']

**large_repo**:
- Run Instructions Recall: 1/1
- Commands Found: ['python main.py']

**monorepo**:

**node_app**:
- Run Instructions Recall: 3/3
- Commands Found: ['npm install', 'npm start', 'npm test']

**python_cli**:
- Run Instructions Recall: 1/1
- Commands Found: ['pip install -r requirements.txt', 'python -m unittest discover', 'python main.py']

**react_app**:
- Run Instructions Recall: 1/1
- Commands Found: ['yarn install']

**rust_cli**:
- Run Instructions Recall: 2/2
- Commands Found: ['cargo build', 'cargo run']

Architecture
------------
**fastapi_app**:
- Patterns Recall: 1/1

**go_app**:

**large_repo**:

**monorepo**:
- Patterns Recall: 1/1

**node_app**:
- Patterns Recall: 1/1

**python_cli**:
- Patterns Recall: 1/1

**react_app**:
- Patterns Recall: 1/1

**rust_cli**:
- Patterns Recall: 1/1

False Positives
---------------
None detected.

False Negatives
---------------
None detected.

Confidence Audit
----------------
HIGH-confidence correct: 11
HIGH-confidence incorrect: 0

MEDIUM-confidence correct: 1
MEDIUM-confidence incorrect: 0

Overall Findings
----------------
- [large_repo] Scanner successfully ignored large directories.
